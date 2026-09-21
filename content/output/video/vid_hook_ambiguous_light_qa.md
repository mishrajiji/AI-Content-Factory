# Overall Status

FAIL

# Video File

- Path: /Users/mishrag/Developer/AI-Content-Factory/content/output/video/assets/vid_hook_ambiguous_light.mp4
- Exists: yes
- Readable/playable: yes
- Size: 2460998 bytes
- Probe tool: mp4-boxes

# Technical Metrics

- Duration: 8.04 seconds (0m 08s)
- Resolution: unknown
- Frame rate: unknown fps
- Video stream: yes
- Audio stream: no
- Video codec: unknown
- Audio codec: unknown

# Checks

- file_exists: PASS — Found /Users/mishrag/Developer/AI-Content-Factory/content/output/video/assets/vid_hook_ambiguous_light.mp4
- file_readable: PASS — File parsed as playable video via mp4-boxes.
- file_size: PASS — 2460998 bytes is within bounds.
- video_stream: PASS — Video stream present (unknown).
- audio_stream: FAIL — No audio stream was found.
- duration: PASS — 8.04 seconds (0m 08s)
- resolution: FAIL — Could not determine resolution.
- frame_rate: FAIL — Could not determine frame rate.
- audio_video_alignment: FAIL — Cannot compare audio and video durations because a stream is missing.
- duration_vs_narration: PASS — Video duration matches narration within 0.35s.
- black_frames: SKIPPED — Black-frame detection needs ffmpeg (blackdetect). ffmpeg was not found.

# Findings

- audio_stream: No audio stream was found.
- resolution: Could not determine resolution.
- frame_rate: Could not determine frame rate.
- audio_video_alignment: Cannot compare audio and video durations because a stream is missing.

# Skipped Checks

- black_frames: Black-frame detection needs ffmpeg (blackdetect). ffmpeg was not found.

# Limitations

- Black-frame detection needs ffmpeg (blackdetect). ffmpeg was not found.

# Reason

audio_stream: No audio stream was found.; resolution: Could not determine resolution.; frame_rate: Could not determine frame rate.; audio_video_alignment: Cannot compare audio and video durations because a stream is missing.
