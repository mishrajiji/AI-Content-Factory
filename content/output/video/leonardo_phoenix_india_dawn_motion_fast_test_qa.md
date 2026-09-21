# Leonardo Motion 2.0 Fast test — Phoenix still to video

## Input

- Input image path: `content/output/video/assets/leonardo_phoenix_india_dawn_test.jpg`
- Source still generation ID: `1f1b5104-7761-6060-9c45-3021ed82d7fd`
- Source generated image ID: `a15416f5-4a43-49b7-ac39-84421374ff60`

## Generation

- Video path: `content/output/video/assets/leonardo_phoenix_india_dawn_motion_fast_test.mp4`
- Generation ID: `1f1b5110-f8a9-6d50-886c-daa975180017`
- Provider: Leonardo.Ai
- Model: `motion_2.0-fast` (`MOTION2FAST`)
- Kind: image-to-video
- Requested duration: 5 seconds (Motion 2.0 Fast has no duration field; clip length is model-default)
- Quality: lowest-cost documented 16:9 Fast setting — `RESOLUTION_480` / `832x480`
- Quantity: 1
- Audio: none requested; output has no audio stream
- Prompt enhance: OFF
- Status: COMPLETE

## Output probe (ffprobe)

- File size: 3556409 bytes
- Duration: 5.031250 seconds
- Resolution: 832x480
- FPS: 32
- Video codec: h264
- Audio stream: none
- Frame count: 161

## Cost / balance

- Pricing calculator (`POST /pricing-calculator`, `MOTION_VIDEO_GENERATION` + `RESOLUTION_480`): `cost` was `null` (no estimate available before submit)
- API-reported generation cost: `0.1047 DOLLARS`
- API tokens consumed: 70 (`apiPaidTokens` 3335 → 3265)
- Remaining API balance: 3265 `apiPaidTokens` + 0 `apiSubscriptionTokens` = **3265**
- Web-app Fast Tokens were not used (recorded web balance 150; not API-usable)

No purchase, top-up, or billing-plan change was made.
