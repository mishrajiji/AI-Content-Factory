# Overall Status

FAIL

# Video File

- Path: /Users/mishrag/Developer/AI-Content-Factory/content/output/video/assets/vid_hook_ambiguous_light_indian_v2.mp4
- Exists: yes
- Readable/playable: yes
- Size: 2768120 bytes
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

- file_exists: PASS — Found /Users/mishrag/Developer/AI-Content-Factory/content/output/video/assets/vid_hook_ambiguous_light_indian_v2.mp4
- file_readable: PASS — File parsed as playable video via ffprobe.
- file_size: PASS — 2768120 bytes is within bounds.
- video_stream: PASS — Video stream present (h264).
- audio_stream: FAIL — No audio stream was found.
- duration: PASS — 8.04 seconds (0m 08s)
- resolution: PASS — 1280x720
- frame_rate: PASS — 24.000 fps
- audio_video_alignment: FAIL — Cannot compare audio and video durations because a stream is missing.
- duration_vs_narration: PASS — Video duration matches narration within 0.35s.
- black_frames: PASS — Black-frame ratio 0.00% is within bounds.

# Findings

- audio_stream: No audio stream was found.
- audio_video_alignment: Cannot compare audio and video durations because a stream is missing.

# Skipped Checks

None.

# Limitations

None.

# Reason

audio_stream: No audio stream was found.; audio_video_alignment: Cannot compare audio and video durations because a stream is missing.
