# Shorts / Reels QA — Miracles & the Supernatural V1

Status: **PASS (3/3)**

Local FFmpeg extraction only. No Leonardo, Runway, OpenAI, ElevenLabs, or other AI APIs were called. The original V1 file was not rewritten.

---

## Source

| Field | Value |
|---|---|
| File | `content/output/video/miracles_supernatural_v1.mp4` |
| Package timestamps | `content/output/publishing/miracles_supernatural_v1_publish_package.md` |
| Source resolution | 1280×720 (16:9) |
| Source FPS | 24 |
| Source duration | 519.67s (8m 40s) |
| Source video | H.264 |
| Source audio | AAC LC, 44100 Hz, mono |
| Source size | 44,643,032 bytes |
| Source MD5 (before and after) | `1508e7b4282647c1c93e633face0f548` |
| V1 modified? | **No** — checksum and size unchanged |

Output crop: centered 9:16 window (`406×720` at `x=437`) then scaled to `1080×1920`. Center crop was chosen after inspecting frames from each segment (corridor vanishing point, crowd/light, prayer hands, Fatima procession, rooftop figure). No stretch; no new captions; existing V1 visuals and narration retained.

---

## Short 1 — Opening question

| Field | Value |
|---|---|
| Output | `content/output/publishing/shorts/miracles_supernatural_short_01.mp4` |
| Hook | क्या हर अनोखी घटना चमत्कार होती है? |
| Timestamps | `0:00` → `0:43` (0.0s → 42.6s) |
| Expected duration | 42.60s |
| Measured duration | 42.62s video / 42.60s audio |
| Resolution | **1080×1920** (9:16) |
| FPS | 24 |
| Video | H.264, yuvj420p |
| Audio | AAC, 44100 Hz, mono, ~155 kb/s |
| File size | 20,501,537 bytes |
| A/V delta | 0.02s |
| Black-frame ratio | 0.00% |
| QA result | **PASS** |

Checks: file exists, playable (ffprobe), duration within 0.35s of requested segment, vertical 9:16, audio stream present, A/V alignment valid, no obvious black-frame issue.

---

## Short 2 — Fatima, competing readings

| Field | Value |
|---|---|
| Output | `content/output/publishing/shorts/miracles_supernatural_short_02.mp4` |
| Hook | बहुत लोगों ने देखा—वर्णन एक जैसे नहीं थे |
| Timestamps | `6:48` → `7:12` (407.8s → 432.2s) |
| Expected duration | 24.40s |
| Measured duration | 24.42s video / 24.40s audio |
| Resolution | **1080×1920** (9:16) |
| FPS | 24 |
| Video | H.264, yuvj420p |
| Audio | AAC, 44100 Hz, mono, ~176 kb/s |
| File size | 17,543,665 bytes |
| A/V delta | 0.02s |
| Black-frame ratio | 0.00% |
| QA result | **PASS** |

Checks: file exists, playable (ffprobe), duration within 0.35s of requested segment, vertical 9:16, audio stream present, A/V alignment valid, no obvious black-frame issue.

---

## Short 3 — Open ending

| Field | Value |
|---|---|
| Output | `content/output/publishing/shorts/miracles_supernatural_short_03.mp4` |
| Hook | सच्चा महसूस होना, अलौकिक कारण सिद्ध होना नहीं है |
| Timestamps | `8:04` → `8:40` (484.2s → 519.6s) |
| Expected duration | 35.40s |
| Measured duration | 35.42s video / 35.37s audio |
| Resolution | **1080×1920** (9:16) |
| FPS | 24 |
| Video | H.264, yuvj420p |
| Audio | AAC, 44100 Hz, mono, ~179 kb/s |
| File size | 21,413,713 bytes |
| A/V delta | 0.05s |
| Black-frame ratio | 0.00% |
| QA result | **PASS** |

Checks: file exists, playable (ffprobe), duration within 0.35s of requested segment, vertical 9:16, audio stream present, A/V alignment valid, no obvious black-frame issue.

---

## Existing test suite

Ran:

```
python3 -m unittest tests.test_video_qa tests.test_video_assembly tests.test_video_config -v
```

Result: **27 tests, OK** (0 failed).

Shorts used a 1080×1920 QA config (social 9:16). Default project QA remains 1280×720 for the long-form V1 file.

---

## Guardrails

- No AI API calls (no Leonardo, Runway, or other generation).
- No new visuals generated.
- No captions/text added.
- Original `miracles_supernatural_v1.mp4` was not modified.
