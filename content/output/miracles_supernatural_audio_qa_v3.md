# Overall Status

FAIL

# Audio File

- Path: content/output/audio/miracles_supernatural_hi_v3.mp3
- Exists: yes
- Readable/playable: yes
- Size: 8314088 bytes
- Format: mpg3
- Probe tool: afinfo

# Technical Metrics

- Duration: 519.60 seconds (8m 40s)
- Sample rate: 44100 Hz
- Channel count: 1
- Bit rate: 127999 bps
- Waveform decoder: afconvert

# Checks

- file_exists: PASS — Found content/output/audio/miracles_supernatural_hi_v3.mp3
- file_readable: PASS — File parsed as playable mpg3 via afinfo.
- file_size: PASS — 8314088 bytes is within bounds.
- duration: PASS — 519.60 seconds (8m 40s)
- sample_rate: PASS — 44100 Hz
- channel_count: PASS — 1 channel(s)
- valid_audio: PASS — File contains a non-empty, parseable audio stream.
- clipping: SKIPPED — Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')
- silence_gaps: SKIPPED — Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')
- duration_vs_script_runtime: FAIL — Actual 519.60 seconds (8m 40s) is outside the expected window 315.99 seconds (5m 16s) to 455.43 seconds (7m 35s) based on script runtime 6.71 minutes (6m 42s) (target 6.00 minutes (6m 00s), difference +117.17s).

# Duration vs Script Runtime

- Script runtime status: PASS
- Script word count: 939
- Estimated duration: 6.71 minutes (6m 42s)
- Target duration: 6.00 minutes (6m 00s)
- Script acceptable range: 6.07 minutes (6m 04s) to 6.79 minutes (6m 47s)
- Actual audio duration: 519.60 seconds (8m 40s)
- Audio acceptable window: 315.99 seconds (5m 16s) to 455.43 seconds (7m 35s)
- Difference from estimate: +117.17 seconds

# Findings

- duration_vs_script_runtime: Actual 519.60 seconds (8m 40s) is outside the expected window 315.99 seconds (5m 16s) to 455.43 seconds (7m 35s) based on script runtime 6.71 minutes (6m 42s) (target 6.00 minutes (6m 00s), difference +117.17s).

# Skipped Checks

- clipping: Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')
- silence_gaps: Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')

# Limitations

- Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')
- Local decode failed (afconvert): Error: ExtAudioFileSetProperty ('cfmt') failed ('fmt?')

# Reason

duration_vs_script_runtime: Actual 519.60 seconds (8m 40s) is outside the expected window 315.99 seconds (5m 16s) to 455.43 seconds (7m 35s) based on script runtime 6.71 minutes (6m 42s) (target 6.00 minutes (6m 00s), difference +117.17s).
