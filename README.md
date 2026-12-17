# PickPart – VideoClipper

PickPart lets you upload a video or provide a supported video URL, define multiple time ranges, and export the selected clips.

## Features
- Local video upload and preview
- Multiple clip ranges with custom MP4 filenames
- Separate MP4 downloads, one ZIP, or one merged MP4
- Backend job progress reporting
- Browser Downloads or a user-selected folder in supported browsers

## Requirements
- Python 3.10+
- FFmpeg and ffprobe installed and available on PATH
- VS Code or another editor
- Chrome or Edge recommended for choosing a save folder

## Run locally on Windows

Open PowerShell in the project root.

### 1. Create and activate the virtual environment
```powershell
py -m venv backend\venv
.\backend\venv\Scripts\Activate.ps1
```
If PowerShell blocks activation for this terminal session:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\backend\venv\Scripts\Activate.ps1
```

### 2. Install Python packages
```powershell
python -m pip install --upgrade pip
pip install -r backend\requirements.txt
```

### 3. Install FFmpeg
Install FFmpeg for Windows and add its `bin` directory to your PATH. Close and reopen the terminal, then verify:
```powershell
ffmpeg -version
```

### 4. Start the backend
From the project root:
```powershell
python -m uvicorn main:app --reload --app-dir backend
```
Backend health check: http://127.0.0.1:8000/  
API documentation: http://127.0.0.1:8000/docs

### 5. Start the frontend
Open `index.html` with the VS Code Live Server extension. The page will usually be available at http://127.0.0.1:5500/index.html.

Keep both the backend terminal and Live Server running.

## Export modes
- **Download separately:** each clip is returned as an individual MP4. Your browser may ask permission to allow multiple downloads.
- **Download all as ZIP:** one ZIP file containing all clips.
- **Merge into one video:** one MP4 containing the clips in the order shown.

## Notes
- Browser folder selection requires a supported browser and a secure context (localhost or HTTPS). If unavailable, the browser's normal Downloads folder is used.
- The backend currently stores job state in memory and is intended for local development. Restarting the backend clears job status.
- Some video sites block automated downloading or require authentication. A 403 response is a source/platform restriction, not something the frontend can override.
- Only process videos you own or have permission to download and edit, and follow the source platform's terms and applicable copyright law.
- Before public deployment, restrict CORS to your frontend domain, add authentication, file-size limits, job cleanup, persistent job storage, and secure URL-fetch protections.
