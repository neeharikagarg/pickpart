import ipaddress
import json
import shutil
import socket
import subprocess
import threading
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
from fastapi import FastAPI, BackgroundTasks, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "outputs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="PickPart VideoClipper API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Restrict to your Vercel domain before deployment.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

JOBS = {}
JOBS_LOCK = threading.Lock()


def update_job(job_id, **values):
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(values)


def validate_video_url(url):
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Please provide a valid HTTP or HTTPS video URL.")
    host = parsed.hostname.lower()
    if host == "localhost" or host.endswith(".localhost"):
        raise ValueError("Local URLs are not supported.")
    try:
        addresses = socket.getaddrinfo(host, None)
        for address in addresses:
            ip = ipaddress.ip_address(address[4][0])
            if not ip.is_global:
                raise ValueError("Private or local network URLs are not allowed.")
    except socket.gaierror:
        raise ValueError("The video URL host could not be reached.")


def download_video_url(url, destination, job_id):
    validate_video_url(url)
    output_template = str(destination / "source.%(ext)s")

    def progress_hook(data):
        if data.get("status") == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)
            if total:
                pct = min(100, downloaded / total * 100)
                speed = data.get("speed")
                eta = data.get("eta")
                speed_text = f"{speed / (1024 * 1024):.2f} MiB/s" if speed else "Calculating speed"
                eta_text = f" | ETA {eta}s" if eta is not None else ""
                update_job(job_id, progress=int(pct * 0.70), stage="Downloading video",
                           message=f"Downloading: {pct:.1f}% | {speed_text}{eta_text}")
            else:
                update_job(job_id, stage="Downloading video", message="Downloading source video...")
        elif data.get("status") == "finished":
            update_job(job_id, progress=70, stage="Preparing video",
                       message="Source download complete. Preparing clips...")

    options = {
        "format": "bestvideo*+bestaudio/best",
        "outtmpl": output_template,
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
        "socket_timeout": 60,
        "retries": 5,
        "fragment_retries": 5,
    }
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            downloader.download([url])
    except Exception as error:
        raise RuntimeError(f"Could not download this video: {str(error)[:400]}")

    candidates = [
        p for p in destination.glob("source.*")
        if p.is_file() and p.suffix.lower() not in (".json", ".part", ".description")
    ]
    if not candidates:
        raise RuntimeError("Downloaded video file was not found.")
    return candidates[0]


def run_ffmpeg(command, job_id=None, progress_start=0, progress_end=100,
               duration_seconds=None, stage="Processing", message_prefix="Processing video"):
    command = command.copy()
    command[1:1] = ["-v", "error", "-progress", "pipe:1", "-nostats"]
    process = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace", bufsize=1
    )
    recent = []
    try:
        for line in process.stdout:
            line = line.strip()
            if line:
                recent.append(line)
                recent = recent[-25:]
            if not line.startswith("out_time_us=") or not duration_seconds or not job_id:
                continue
            try:
                elapsed = int(line.split("=", 1)[1]) / 1_000_000
            except ValueError:
                continue
            pct = min(100, max(0, elapsed / duration_seconds * 100))
            overall = progress_start + (progress_end - progress_start) * pct / 100
            update_job(job_id, progress=int(overall), stage=stage,
                       message=f"{message_prefix}: {pct:.1f}%")
        code = process.wait()
        if code:
            raise RuntimeError("FFmpeg error: " + "\n".join(recent)[-1800:])
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()


def create_zip(paths, zip_path):
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in paths:
            archive.write(path, path.name)


def process_job(job_id, input_path, clips, mode):
    job_dir = OUTPUT_DIR / job_id
    try:
        update_job(job_id, status="processing", progress=70,
                   stage="Preparing clips", message="Preparing video clips...")
        output_files = []
        used_names = set()
        count = len(clips)

        for index, clip in enumerate(clips, start=1):
            start, end, filename = float(clip["start"]), float(clip["end"]), clip["filename"]
            if start < 0 or end <= start:
                raise RuntimeError(f"Invalid timestamps in Clip {index}.")
            if (not isinstance(filename, str) or not filename.lower().endswith(".mp4")
                    or not filename[:-4]
                    or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
                           for c in filename[:-4])):
                raise RuntimeError(f"Invalid filename in Clip {index}.")
            if filename.lower() in used_names:
                raise RuntimeError("Clip filenames must be unique.")
            used_names.add(filename.lower())

            output_path = job_dir / filename
            p_start = 70 + ((index - 1) / count) * 20
            p_end = 70 + (index / count) * 20
            run_ffmpeg(
                ["ffmpeg", "-y", "-ss", str(start), "-i", str(input_path),
                 "-t", str(end - start), "-c:v", "libx264", "-c:a", "aac",
                 "-movflags", "+faststart", str(output_path)],
                job_id, p_start, p_end, end - start, "Extracting clips",
                f"Extracting clip {index} of {count}"
            )
            if not output_path.is_file() or output_path.stat().st_size == 0:
                raise RuntimeError(f"Clip {index} was not created successfully.")
            output_files.append(output_path)
            update_job(job_id, progress=int(p_end), stage="Extracting clips",
                       message=f"Extracted clip {index} of {count}")

        if mode == "separate":
            result_filename = None
            result_files = [p.name for p in output_files]
        elif mode == "zip":
            update_job(job_id, progress=95, stage="Creating ZIP", message="Preparing your ZIP file...")
            result_path = job_dir / "pickpart_clips.zip"
            create_zip(output_files, result_path)
            result_filename, result_files = result_path.name, []
        else:
            update_job(job_id, progress=92, stage="Merging clips", message="Merging your clips...")
            concat_file = job_dir / "concat.txt"
            with concat_file.open("w", encoding="utf-8") as handle:
                for path in output_files:
                    safe = str(path.resolve()).replace("\\", "/").replace("'", "'\\''")
                    handle.write(f"file '{safe}'\n")
            result_path = job_dir / "pickpart_merged.mp4"
            total_duration = sum(float(c["end"]) - float(c["start"]) for c in clips)
            run_ffmpeg(
                ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_file),
                 "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", str(result_path)],
                job_id, 92, 99, total_duration, "Merging clips", "Merging clips"
            )
            result_filename, result_files = result_path.name, []

        update_job(job_id, status="completed", progress=100, stage="Completed",
                   message="Your video is ready.", result_filename=result_filename,
                   result_files=result_files, mode=mode)
    except Exception as error:
        update_job(job_id, status="failed", stage="Error", message=str(error)[:1000])


def process_url_job(job_id, url, source_dir, clips, mode):
    try:
        update_job(job_id, status="processing", progress=0, stage="Downloading video",
                   message="Downloading source video...")
        source = download_video_url(url, source_dir, job_id)
        process_job(job_id, source, clips, mode)
    except Exception as error:
        update_job(job_id, status="failed", stage="Error", message=str(error)[:1000])


@app.get("/")
def home():
    return {"message": "PickPart backend is running"}


@app.post("/process")
async def process_video(
    background_tasks: BackgroundTasks,
    clips: str = Form(...),
    mode: str = Form("separate"),
    video: UploadFile | None = File(None),
    video_url: str | None = Form(None),
):
    job_id = str(uuid.uuid4())
    job_dir = OUTPUT_DIR / job_id
    source_dir = job_dir / "source"
    try:
        has_file = video is not None and bool(video.filename)
        has_url = bool(video_url and video_url.strip())
        if has_file == has_url:
            raise HTTPException(400, "Provide either a video upload or a video URL, not both.")
        if mode not in ("separate", "zip", "merge"):
            raise HTTPException(400, "Invalid download mode.")
        try:
            clip_list = json.loads(clips)
        except json.JSONDecodeError:
            raise HTTPException(400, "Invalid clip configuration.")
        if not isinstance(clip_list, list) or not clip_list:
            raise HTTPException(400, "At least one clip is required.")
        if len(clip_list) > 100:
            raise HTTPException(400, "Maximum 100 clips per job.")
        for item in clip_list:
            if not isinstance(item, dict) or not {"start", "end", "filename"} <= item.keys():
                raise HTTPException(400, "Each clip needs start, end and filename fields.")

        job_dir.mkdir(parents=True)
        source_dir.mkdir(parents=True)
        with JOBS_LOCK:
            JOBS[job_id] = {
                "status": "queued", "progress": 0, "stage": "Queued",
                "message": "Your job is queued.", "result_filename": None,
                "result_files": [], "mode": mode
            }

        if has_file:
            ext = Path(video.filename).suffix.lower()
            if ext not in (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"):
                raise HTTPException(400, "Unsupported video file type.")
            input_path = source_dir / f"source{ext}"
            with input_path.open("wb") as target:
                shutil.copyfileobj(video.file, target)
            update_job(job_id, progress=65, stage="Upload complete",
                       message="Video uploaded. Preparing clips...")
            background_tasks.add_task(process_job, job_id, input_path, clip_list, mode)
        else:
            background_tasks.add_task(process_url_job, job_id, video_url.strip(),
                                       source_dir, clip_list, mode)
        return {"job_id": job_id}
    except HTTPException:
        shutil.rmtree(job_dir, ignore_errors=True)
        with JOBS_LOCK:
            JOBS.pop(job_id, None)
        raise
    except Exception as error:
        shutil.rmtree(job_dir, ignore_errors=True)
        with JOBS_LOCK:
            JOBS.pop(job_id, None)
        raise HTTPException(500, str(error)[:500])
    finally:
        if video is not None:
            await video.close()


@app.get("/status/{job_id}")
def get_status(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found.")
    return job


@app.get("/download/{job_id}")
def download_bundle(job_id: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job or job.get("status") != "completed":
        raise HTTPException(404, "Result is not ready.")
    filename = job.get("result_filename")
    if not filename:
        raise HTTPException(400, "This job has individual clip files; request a specific filename.")
    path = (OUTPUT_DIR / job_id / filename).resolve()
    if path.parent != (OUTPUT_DIR / job_id).resolve() or not path.is_file():
        raise HTTPException(404, "Result file not found.")
    media = "application/zip" if path.suffix.lower() == ".zip" else "video/mp4"
    return FileResponse(path, filename=filename, media_type=media)


@app.get("/download/{job_id}/{filename}")
def download_individual(job_id: str, filename: str):
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job or job.get("status") != "completed" or job.get("mode") != "separate":
        raise HTTPException(404, "Individual clip is not ready.")
    if filename not in job.get("result_files", []):
        raise HTTPException(404, "Requested clip was not found.")
    path = (OUTPUT_DIR / job_id / filename).resolve()
    if path.parent != (OUTPUT_DIR / job_id).resolve() or not path.is_file():
        raise HTTPException(404, "Clip file not found.")
    return FileResponse(path, filename=filename, media_type="video/mp4")
