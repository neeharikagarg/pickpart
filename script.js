const clipsContainer = document.getElementById("clipsContainer");
const addClipBtn = document.getElementById("addClipBtn");
const videoUrl = document.getElementById("videoUrl");
const videoFile = document.getElementById("videoFile");
const videoPreview = document.getElementById("videoPreview");
const processBtn = document.getElementById("processBtn");
const statusMessage = document.getElementById("statusMessage");

const API_URL = "http://127.0.0.1:8000";
let selectedFolder = null;
let isProcessing = false;

if (!clipsContainer || !addClipBtn || !videoUrl || !videoFile ||
    !videoPreview || !processBtn || !statusMessage) {
  throw new Error("PickPart: Required HTML elements are missing. Check index.html.");
}

// Add Save Location and Progress above the status and Process button.
const toolsHost = document.getElementById("processingTools");
toolsHost.innerHTML = `
  <div class="folder-section">
    <label><strong>Save Location</strong></label>
    <div class="folder-controls">
      <span id="folderName">Default browser download folder</span>
      <button type="button" id="chooseFolderBtn">Choose Folder</button>
    </div>
    <small>Folder selection is supported in compatible browsers (Chrome/Edge on localhost or HTTPS).</small>
  </div>
  <div class="progress-section">
    <div class="progress-heading">
      <strong id="progressStage">Ready</strong>
      <span id="progressPercent">0%</span>
    </div>
    <div class="progress-track"><div id="progressBar" class="progress-bar"></div></div>
    <p id="progressDetail">Choose a video to get started.</p>
  </div>
`;

const folderName = document.getElementById("folderName");
const chooseFolderBtn = document.getElementById("chooseFolderBtn");
const progressStage = document.getElementById("progressStage");
const progressPercent = document.getElementById("progressPercent");
const progressBar = document.getElementById("progressBar");
const progressDetail = document.getElementById("progressDetail");

function updateProgress(percent, stage, detail) {
  const value = Math.max(0, Math.min(100, Number(percent) || 0));
  progressBar.style.width = `${value}%`;
  progressPercent.textContent = `${Math.round(value)}%`;
  progressStage.textContent = stage || "Processing";
  progressDetail.textContent = detail || "";
}

chooseFolderBtn.addEventListener("click", async () => {
  if (!window.showDirectoryPicker) {
    statusMessage.textContent = "Folder selection is not supported here. Browser Downloads will be used.";
    return;
  }
  try {
    const handle = await window.showDirectoryPicker({ id: "pickpart-save-folder", mode: "readwrite" });
    const permission = await handle.requestPermission({ mode: "readwrite" });
    if (permission !== "granted") throw new Error("Folder write permission was not granted.");
    selectedFolder = handle;
    folderName.textContent = handle.name;
    statusMessage.textContent = "Save folder selected.";
  } catch (error) {
    if (error.name !== "AbortError") statusMessage.textContent = error.message;
  }
});

let clipSequence = 0;
function addClip() {
  clipSequence += 1;
  const card = document.createElement("div");
  card.className = "clip-card";
  card.innerHTML = `
    <div class="clip-title">
      <strong>Clip</strong>
      <button type="button" class="remove-btn">Remove</button>
    </div>
    <div class="clip-fields">
      <div><label>Start Time</label><input type="text" class="start-time" placeholder="HH:MM:SS"></div>
      <div><label>End Time</label><input type="text" class="end-time" placeholder="HH:MM:SS"></div>
      <div><label>File Name</label><input type="text" class="clip-name" placeholder="my_clip.mp4" value="clip_${clipSequence}.mp4"></div>
    </div>`;
  card.querySelector(".remove-btn").addEventListener("click", () => {
    if (clipsContainer.querySelectorAll(".clip-card").length <= 1) return;
    card.remove();
    updateClipNumbers();
  });
  clipsContainer.appendChild(card);
  updateClipNumbers();
}
function updateClipNumbers() {
  const cards = [...clipsContainer.querySelectorAll(".clip-card")];
  cards.forEach((card, i) => {
    card.querySelector(".clip-title strong").textContent = `Clip ${i + 1}`;
    card.querySelector(".remove-btn").disabled = cards.length === 1;
  });
}
addClipBtn.addEventListener("click", addClip);
addClip();

videoFile.addEventListener("change", () => {
  const file = videoFile.files[0];
  if (!file) return;
  if (!file.type.startsWith("video/")) {
    statusMessage.textContent = "Please select a valid video file.";
    videoFile.value = "";
    return;
  }
  if (videoPreview.src.startsWith("blob:")) URL.revokeObjectURL(videoPreview.src);
  videoPreview.src = URL.createObjectURL(file);
  videoPreview.hidden = false;
  videoUrl.value = "";
  statusMessage.textContent = "Video selected successfully.";
  updateProgress(0, "Ready", "Enter clip timestamps and click Process & Download.");
});

videoUrl.addEventListener("input", () => {
  if (videoUrl.value.trim()) {
    videoFile.value = "";
    videoPreview.removeAttribute("src");
    videoPreview.hidden = true;
  }
});

function timeToSeconds(value) {
  if (!/^\d{2,}:\d{2}:\d{2}$/.test(value)) return null;
  const [hours, minutes, seconds] = value.split(":").map(Number);
  if (minutes > 59 || seconds > 59) return null;
  return hours * 3600 + minutes * 60 + seconds;
}
function getClips() {
  const cards = [...clipsContainer.querySelectorAll(".clip-card")];
  const clips = cards.map((card, index) => {
    const startText = card.querySelector(".start-time").value.trim();
    const endText = card.querySelector(".end-time").value.trim();
    const filename = card.querySelector(".clip-name").value.trim();
    if (!startText || !endText || !filename) throw new Error(`Complete all fields in Clip ${index + 1}.`);
    const start = timeToSeconds(startText);
    const end = timeToSeconds(endText);
    if (start === null || end === null) throw new Error(`Invalid timestamp in Clip ${index + 1}. Use HH:MM:SS.`);
    if (end <= start) throw new Error(`End time must be after start time in Clip ${index + 1}.`);
    if (!/^[a-zA-Z0-9_-]+\.mp4$/i.test(filename)) throw new Error(`Invalid filename in Clip ${index + 1}. Use letters, numbers, _ or - and .mp4.`);
    return { start, end, filename };
  });
  const names = clips.map(c => c.filename.toLowerCase());
  if (new Set(names).size !== names.length) throw new Error("Each clip must have a unique filename.");
  return clips;
}
function triggerBrowserDownload(blob, filename) {
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
}
async function saveResult(blob, filename) {
  if (!blob || !blob.size) throw new Error(`The result ${filename} is empty.`);
  if (selectedFolder) {
    const permission = await selectedFolder.requestPermission({ mode: "readwrite" });
    if (permission !== "granted") throw new Error("Permission to write to the selected folder was denied.");
    const handle = await selectedFolder.getFileHandle(filename, { create: true });
    const writable = await handle.createWritable();
    await writable.write(blob);
    await writable.close();
    return `Saved ${filename} to ${selectedFolder.name}.`;
  }
  triggerBrowserDownload(blob, filename);
  return `Browser download started for ${filename}.`;
}
async function fetchJobStatus(jobId) {
  while (true) {
    const response = await fetch(`${API_URL}/status/${jobId}`, { cache: "no-store" });
    if (!response.ok) throw new Error("Could not check processing status.");
    const job = await response.json();
    updateProgress(job.progress || 0, job.stage || "Processing", job.message || "Working...");
    if (job.status === "completed") return job;
    if (job.status === "failed") throw new Error(job.message || "Video processing failed.");
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
}
async function fetchAndSave(jobId, filename) {
  const response = await fetch(`${API_URL}/download/${jobId}/${encodeURIComponent(filename)}`);
  if (!response.ok) throw new Error(`Could not download ${filename}.`);
  const blob = await response.blob();
  return saveResult(blob, filename);
}

processBtn.addEventListener("click", async () => {
  if (isProcessing) return;
  try {
    const url = videoUrl.value.trim();
    const file = videoFile.files[0];
    if (!url && !file) throw new Error("Please enter a video URL or upload a video.");
    if (url && file) throw new Error("Use either a video URL or a local file, not both.");
    if (url && !/^https?:\/\//i.test(url)) throw new Error("Please enter a valid HTTP or HTTPS video URL.");
    if (file && !file.type.startsWith("video/")) throw new Error("Please select a valid video file.");

    const clips = getClips();
    const selectedMode = document.querySelector('input[name="downloadMode"]:checked');
    if (!selectedMode) throw new Error("Please select a download option.");

    const data = new FormData();
    data.append("clips", JSON.stringify(clips));
    data.append("mode", selectedMode.value);
    if (file) data.append("video", file);
    else data.append("video_url", url);

    isProcessing = true;
    processBtn.disabled = true;
    processBtn.textContent = "Processing...";
    statusMessage.textContent = "Keep this page open while your video is processing.";
    updateProgress(0, "Starting", "Sending your video to PickPart backend...");

    const response = await fetch(`${API_URL}/process`, { method: "POST", body: data });
    if (!response.ok) {
      let message = "Could not start video processing.";
      try { const body = await response.json(); message = body.detail || message; } catch {}
      throw new Error(message);
    }
    const { job_id: jobId } = await response.json();
    if (!jobId) throw new Error("Backend did not return a job ID.");

    const job = await fetchJobStatus(jobId);
    updateProgress(98, "Preparing downloads", "Your processed files are ready.");

    let messages = [];
    if (job.mode === "separate") {
      const names = job.result_files || [];
      if (!names.length) throw new Error("Backend did not return the individual clip filenames.");
      for (let i = 0; i < names.length; i++) {
        updateProgress(98 + (i / names.length) * 2, "Saving clips", `Saving clip ${i + 1} of ${names.length}...`);
        messages.push(await fetchAndSave(jobId, names[i]));
        await new Promise(resolve => setTimeout(resolve, 350));
      }
    } else {
      const filename = job.result_filename;
      if (!filename) throw new Error("Backend did not return the result filename.");
      const resultResponse = await fetch(`${API_URL}/download/${jobId}`);
      if (!resultResponse.ok) throw new Error("Could not retrieve the processed result.");
      messages.push(await saveResult(await resultResponse.blob(), filename));
    }
    updateProgress(100, "Completed", "All requested output files are ready.");
    statusMessage.textContent = `Processing completed. ${messages.join(" ")}`;
  } catch (error) {
    console.error("PickPart error:", error);
    statusMessage.textContent = error.message || "An unexpected error occurred.";
    updateProgress(0, "Error", error.message || "Processing failed.");
  } finally {
    isProcessing = false;
    processBtn.disabled = false;
    processBtn.textContent = "Process & Download";
  }
});

updateProgress(0, "Ready", "Choose a video, add clip details, and click Process & Download.");
