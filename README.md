# pickpart
# PickPart – VideoClipper

**Cut. Merge. Download.**

PickPart is a web-based video clipping application designed to make extracting multiple video segments simple and convenient.

Users can provide a video URL, define multiple start and end timestamps, assign custom filenames, and choose how they want to download the resulting clips.

## Features

### Video Input
- Enter a video URL.
- Upload a video from your computer.
- Preview uploaded videos.

### Multiple Clip Selection
- Create up to 20 clips initially.
- Add more clips whenever required.
- Specify start and end timestamps in `HH:MM:SS` format.
- Assign a custom filename to each clip.
- Remove unwanted clips.

### Download Options
Choose from three export options:

1. **Download Separately** – Download each clip as an individual MP4 file.
2. **Download as ZIP** – Package all selected clips into one ZIP archive.
3. **Merge Clips** – Combine selected clips into a single MP4 video.

### Planned Enhancements
- Drag-and-drop clip reordering.
- Save and reuse timestamp configurations.
- Preview individual clip segments.
- Validate timestamps against video duration.
- Processing progress and download status.
- Backend video processing using FFmpeg.

## Technology Stack

| Component | Technology |
|---|---|
| Frontend | HTML, CSS, JavaScript |
| Backend | Python,