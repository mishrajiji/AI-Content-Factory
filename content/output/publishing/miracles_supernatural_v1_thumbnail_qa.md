# Thumbnail QA — Miracles & the Supernatural V1

Status: PASS for a single production still. Video, script, and production plan were not modified.

## Selected concept

- **Concept:** Thumbnail concept 1 — Ambiguous light (pairs with Title A)
- **Approved text:** `चमत्कार या नहीं?`
- **Why this concept:** It matches the V1 hook (contemporary Indian crowd + distant ambiguous light + the video’s opening question). It is immediately readable at YouTube thumbnail size, stays documentary rather than spectacle, and does not claim the light is divine.

## Source packaging reference

- Packaging: `content/output/publishing/miracles_supernatural_v1_packaging.md` §2 Thumbnail concept 1
- Final video: `content/output/video/miracles_supernatural_v1.mp4` (unchanged)
- Final script: `content/scripts/miracles_supernatural_script_hi_v3.md` (unchanged)
- Research: `content/output/miracles_supernatural_research.md` (read only)

## Generation

| Field | Value |
|---|---|
| Provider | Leonardo.Ai (`LeonardoProvider.generate_still_if_free`) |
| Kind | text-to-image still (quantity 1) |
| Model | `phoenix-v1.0` FAST (`modelId` `de7d3faf-762f-48e0-b3b7-9d0ac3a3fcf3`) |
| Style | cinematic documentary (`style_ids` cinematic) |
| Prompt enhance | OFF |
| Generation ID | `1f1b5549-cc23-6690-aae3-2d24b255f41d` |
| Image ID | `0cb9e078-eb9b-4248-8c7f-bc4e9f112800` |
| Requested resolution | 1280×720 (16:9) |
| Returned resolution | 1280×720 |
| Images in this job | 1 |
| Status | COMPLETE |
| Video generation | none (`VIDEO_GENERATION_ENABLED=false`; no Motion request) |
| Automatic retries | none |
| Variations | none |

Hindi type was not requested from Leonardo. The visual was generated with `no text / no caption`. Exact packaging wording was applied locally after download (this machine’s ffmpeg build has no `drawtext` filter). Overlay used Kohinoor Devanagari Bold, upper-left third, glow on the right left unobstructed.

## Cost / balance

Pre-generation `GET /me`:

- API paid tokens: 2725
- API subscription tokens: 0
- API balance: **2725**
- Web-app Fast Tokens: 150 (recorded only; not used)

Budget guard (`check_production_budget` / `require_production_budget`, 1 Phoenix still, 0 Motion):

- Estimated cost: 10 API tokens / $0.015 (observed Phoenix FAST 1280×720 fallback; pricing calculator did not return a still cost)
- Sufficient: yes
- No purchase, top-up, or billing-plan change

Post-generation:

- API-reported generation cost: `0.015 DOLLARS`
- API tokens consumed: **10** (2725 → 2715)
- Remaining API balance: **2715** (`apiPaidTokens` 2715 + `apiSubscriptionTokens` 0)
- Web-app tokens unused

## File validation

- Path: `content/output/publishing/assets/miracles_supernatural_v1_thumbnail.jpg`
- Exists: yes
- Readable JPEG: yes (`JFIF` / `sips` format jpeg)
- Resolution: 1280×720
- Aspect ratio: 16:9 landscape
- Duplicate thumbnail generations: none (one POST `/generations`, one `generated_images` entry)
- Video file size/mtime unchanged: yes (44643032 bytes)

## Checks

- file_exists: PASS
- jpeg_readable: PASS
- landscape_16_9: PASS
- expected_resolution_1280x720: PASS
- exactly_one_image_generation: PASS
- no_video_generation: PASS
- budget_guard_before_submit: PASS
- packaging_text_exact: PASS (`चमत्कार या नहीं?`)
- no_retry: PASS

## Notes

- `VIDEO_GENERATION_ENABLED` stayed false. `generate_still_if_free` is the existing still path and does not enable Motion.
- Runway was not used.
- Leonardo API key was not logged or written to this report.
