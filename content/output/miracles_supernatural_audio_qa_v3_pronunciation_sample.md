# Overall Status

PASS

# Audio File

- Path: content/output/audio/samples/miracles_supernatural_hi_v3_pronunciation_sample.mp3
- Exists: yes
- Readable/playable: yes
- Size: 472337 bytes
- Format: mpg3
- Probe tool: afinfo

# Technical Metrics

- Duration: 29.49 seconds (0m 29s)
- Sample rate: 44100 Hz
- Channel count: 1
- Bit rate: 127999 bps
- Waveform decoder: afconvert

# Checks

- file_exists: PASS — Found content/output/audio/samples/miracles_supernatural_hi_v3_pronunciation_sample.mp3
- file_readable: PASS — File parsed as playable mpg3 via afinfo.
- file_size: PASS — 472337 bytes is within bounds.
- duration: PASS — 29.49 seconds (0m 29s)
- sample_rate: PASS — 44100 Hz
- channel_count: PASS — 1 channel(s)
- valid_audio: PASS — File contains a non-empty, parseable audio stream.
- clipping: PASS — No significant clipping (peak 0.706, clipped samples 0.0000%).
- silence_gaps: PASS — Longest interior gap 0.80s; leading 0.10s; trailing 0.40s.
- duration_vs_script_runtime: PASS — Actual 29.49 seconds (0m 29s) matches script runtime estimate 0.56 minutes (0m 34s) (difference -4.36s; window 16.94 seconds (0m 17s) to 64.06 seconds (1m 04s)).

# Duration vs Script Runtime

- Script runtime status: PASS
- Script word count: 79
- Estimated duration: 0.56 minutes (0m 34s)
- Target duration: 0.56 minutes (0m 34s)
- Script acceptable range: 0.35 minutes (0m 21s) to 1.00 minutes (1m 00s)
- Actual audio duration: 29.49 seconds (0m 29s)
- Audio acceptable window: 16.94 seconds (0m 17s) to 64.06 seconds (1m 04s)
- Difference from estimate: -4.36 seconds

# Findings

None.

# Skipped Checks

None.

# Limitations

None.

# Reason

None.
