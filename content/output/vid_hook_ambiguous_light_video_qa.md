# Overall Status

FAIL

# Video File

- Path: content/output/video/assets/vid_hook_ambiguous_light.mp4
- Exists: yes
- Readable/playable: yes
- Size: 2460998 bytes
- Probe tool: ffprobe

# Technical Metrics

- Duration: 8.04 seconds (0m 08s)
- Resolution: 1280x720
- Frame rate: 24.0 fps
- Video stream: yes
- Audio stream: no
- Video codec: h264
- Audio codec: unknown

# Checks

- file_exists: PASS — Found content/output/video/assets/vid_hook_ambiguous_light.mp4
- file_readable: PASS — File parsed as playable video via ffprobe.
- file_size: PASS — 2460998 bytes is within bounds.
- video_stream: PASS — Video stream present (h264).
- audio_stream: FAIL — No audio stream was found.
- duration: PASS — 8.04 seconds (0m 08s)
- resolution: PASS — 1280x720
- frame_rate: PASS — 24.000 fps
- audio_video_alignment: FAIL — Cannot compare audio and video durations because a stream is missing.
- duration_vs_narration: FAIL — Video 8.04 seconds (0m 08s) differs from narration 519.60 seconds (8m 40s) by 511.56s.
- black_frames: PASS — Black-frame ratio 0.00% is within bounds.

# Findings

- audio_stream: No audio stream was found.
- audio_video_alignment: Cannot compare audio and video durations because a stream is missing.
- duration_vs_narration: Video 8.04 seconds (0m 08s) differs from narration 519.60 seconds (8m 40s) by 511.56s.

# Skipped Checks

None.

# Limitations

None.

# Reason

audio_stream: No audio stream was found.; audio_video_alignment: Cannot compare audio and video durations because a stream is missing.; duration_vs_narration: Video 8.04 seconds (0m 08s) differs from narration 519.60 seconds (8m 40s) by 511.56s.
