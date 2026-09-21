# Miracles & the Supernatural — Production Visual Plan

Cost-efficient visual plan for the first production cut. Narration, voice, and
production audio are unchanged. No paid visual generation was performed.

- Source scene plan: `content/output/video/miracles_supernatural_scene_plan.json`
- Source script: `content/scripts/miracles_supernatural_script_hi_v3.md`
- Source audio: `content/output/audio/miracles_supernatural_hi_v3.mp3` (519.6s)

## Scene overview

| Scene | Time | Visual Strategy | Assets | Notes |
|---|---|---|---:|---|
| 1. hook | 0:00–0:43 | Montage of two stills and one motion beat, then a title question overlay. | 4 | generated_image:img_hospital_corridor; generated_video:vid_hook_ambiguous_light; generated_image:img_prayer_uncertainty; text_overlay:txt_hook_question |
| 2. interpretation | 0:43–1:41 | Establishing observers still, then a three-question evidence graphic. | 2 | generated_image:img_observers_ambiguous_event; motion_graphic:mg_three_questions |
| 3. agency_detection | 1:41–2:06 | One generated night interior clip; motion is the idea. | 1 | generated_video:vid_agency_night |
| 4. apophenia | 2:06–2:26 | One cloud-pattern clip held under the full explanation. | 1 | generated_video:vid_apophenia_clouds |
| 5. confirmation_bias | 2:26–2:55 | Reuse the prayer plate, then a memory-board motion graphic. | 2 | reuse:img_prayer_uncertainty; motion_graphic:mg_confirmation_bias |
| 6. memory | 2:55–3:21 | One generated clip of a reconstructed recollection. | 1 | generated_video:vid_memory_reconstruction |
| 7. meaning_and_social_influence | 3:21–4:28 | Three stills at topic shifts: intensity, hope, social spread. | 3 | generated_image:img_vivid_experience; generated_image:img_grief_and_hope; generated_image:img_story_transmission |
| 8. scientific_framework | 4:28–5:11 | Lab establishing still, then criteria motion graphic. | 2 | generated_image:img_science_lab_board; motion_graphic:mg_science_criteria |
| 9. step_trial | 5:11–5:54 | Reuse hospital plate, then study-design motion graphic. | 2 | reuse:img_hospital_corridor; motion_graphic:mg_step_trial |
| 10. medical_recovery | 5:54–6:18 | Single educational timeline graphic for natural explanations. | 1 | motion_graphic:mg_medical_recovery |
| 11. lourdes | 6:18–6:48 | Pilgrim still, archival still, then selection-effect graphic. | 3 | generated_image:img_lourdes_pilgrims; generated_image:img_lourdes_records; motion_graphic:mg_selection_effect |
| 12. fatima | 6:48–7:12 | One atmospheric crowd clip, then competing-hypothesis graphic. | 2 | generated_video:vid_fatima_crowd; motion_graphic:mg_fatima_hypotheses |
| 13. competing_viewpoints | 7:12–8:04 | Three portrait stills, one per honest position. | 3 | generated_image:img_viewpoint_skeptic; generated_image:img_viewpoint_faith; generated_image:img_viewpoint_agnostic |
| 14. open_question | 8:04–8:40 | Generated reflective pullback, reused opening light, final question card. | 3 | generated_video:vid_closing_reflection; reuse:vid_hook_ambiguous_light; text_overlay:txt_open_question |

## Asset totals

- **total_unique_assets:** 27
- **generated_video_count:** 6
- **generated_image_count:** 12
- **motion_graphic_count:** 7
- **text_overlay_count:** 2
- **reuse_count:** 3
- **estimated Leonardo Phoenix stills:** 12
- **estimated Leonardo Motion 2.0 Fast clips:** 6
- **estimated Runway-generated assets (unused fallback):** 0

Original scene plan implied ~99 five-second generated clips if every video scene
was filled with generated footage. This plan treats video as a scarce resource.

## Unique assets

### `img_hospital_corridor` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 1, 9
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Photoreal documentary still: empty contemporary Indian hospital corridor at dusk, one vacant bed visible through an open door, muted teal and warm practical lights, no miracle glow, no identifiable patient, cinematic 1280x720

### `vid_hook_ambiguous_light` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: yes
- Used in scenes: 1, 14
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Cinematic documentary clip of a contemporary Indian crowd of mixed ages in everyday clothing looking toward an indistinct glow in the distance. Light remains ambiguous, not a confirmed apparition. Soft handheld drift, muted gold and blue, realistic Indian faces, no traditional costume spectacle, no text, no logos

### `img_prayer_uncertainty` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 1, 5
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Close documentary still of adult Indian hands in quiet prayer, face partly out of frame, ordinary contemporary indoor light, uncertainty rather than ecstasy, no temple or religious symbol centered as proof, photoreal, 1280x720

### `txt_hook_question` (text_overlay)

- Estimated duration: 6.6s
- Can reuse elsewhere: no
- Used in scenes: 1
- Provider: local
- Model: n/a
- Prompt: Minimal Hindi title card over a darkened still: 'क्या हर अनोखी घटना चमत्कार होती है?' Clean sans-serif, slow fade, no spectacle

### `img_observers_ambiguous_event` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 2
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Wide documentary still: several Indian civilians of different ages in everyday clothing observing the same ambiguous outdoor event in an ordinary neighborhood, mixed expressions, faint abstract cultural motifs without naming a religion or showing a temple, overcast light, 1280x720

### `mg_three_questions` (motion_graphic)

- Estimated duration: 40.1s
- Can reuse elsewhere: no
- Used in scenes: 2
- Provider: local
- Model: n/a
- Prompt: Editorial motion graphic with three sequential cards in Hindi/English: 1 unusual event, 2 accurate report, 3 supernatural cause. Neutral evidence board, no miracle imagery, calm kinetic type

### `vid_agency_night` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: no
- Used in scenes: 3
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Nighttime interior documentary clip: an Indian person in an ordinary contemporary Indian home reacts to an unclear sound, curtain shifts, shadows move, no ghost or figure is revealed. Natural low light, subtle tension, photoreal, single continuous take feeling

### `vid_apophenia_clouds` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: no
- Used in scenes: 4
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Time-lapse documentary clip of ordinary monsoon clouds in which a face-like pattern briefly appears and dissolves back into randomness. No divine figure, restrained wonder, photoreal sky

### `mg_confirmation_bias` (motion_graphic)

- Estimated duration: 20.8s
- Can reuse elsewhere: no
- Used in scenes: 5
- Provider: local
- Model: n/a
- Prompt: Motion graphic memory board: one vividly highlighted 'answered' prayer versus many faded unanswered entries; a prediction label is rewritten after an event. Neutral documentary type, no endorsement of any faith

### `vid_memory_reconstruction` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: no
- Used in scenes: 6
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Intimate documentary clip of an Indian person recalling an intense event while the remembered image subtly restitches: a detail shifts, a blank is filled by a later explanation. Ordinary contemporary room, photoreal, not horror, confidence separated from accuracy

### `img_vivid_experience` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 7
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Close documentary portrait of an Indian adult after an intense personal experience, eyes wet, ordinary contemporary Indian room, earthly lighting, everyday clothing, no supernatural proof in frame, 1280x720

### `img_grief_and_hope` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 7
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Respectful still of a contemporary Indian hospital waiting area at dawn: two Indian family members holding hands, empty chair, window light, no staged miracle recovery, photoreal 1280x720

### `img_story_transmission` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 7
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Documentary still of an Indian family conversation around a table with a book and a muted television in the background. Communal storytelling in a contemporary Indian home, everyday clothing, no ridicule, warm practical light, 1280x720

### `img_science_lab_board` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 8
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Clean modern research-room still: evidence board, notebooks, and instruments, no people in identifiable close-up, cool daylight, documentary 1280x720

### `mg_science_criteria` (motion_graphic)

- Estimated duration: 29.1s
- Can reuse elsewhere: no
- Used in scenes: 8
- Provider: local
- Model: n/a
- Prompt: Motion graphic of scientific tests for a claim: clear event, independent evidence, reduced error/deception, repeatability. A final panel remains blank for an untestable supernatural cause without a prediction

### `mg_step_trial` (motion_graphic)

- Estimated duration: 32.7s
- Can reuse elsewhere: no
- Used in scenes: 9
- Provider: local
- Model: n/a
- Prompt: Neutral reconstruction of the STEP trial: randomized groups, intercessory prayer assignment, heart-bypass recovery, 2006 American Heart Journal. Show complication comparison without a universal conclusion about all prayer

### `mg_medical_recovery` (motion_graphic)

- Estimated duration: 24.9s
- Can reuse elsewhere: no
- Used in scenes: 10
- Provider: local
- Model: n/a
- Prompt: Medical timeline motion graphic: fluctuating illness, delayed treatment effect, uncertain diagnosis, regression to the mean, placebo, incomplete records, and success-case selection. No invented patient or disease

### `img_lourdes_pilgrims` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 11
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Respectful wide still of a Catholic pilgrimage crowd at Lourdes in southwestern France: rain, candles, Pyrenees-town shrine architecture, historically European pilgrims. Inspired by Lourdes without copying a copyrighted photograph. No instant miraculous cure shown as fact, 1280x720

### `img_lourdes_records` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 11
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Archival-style still of medical review folders and annotated pages on a wooden desk in a Lourdes medical-bureau setting. Fictionalized French/European documents, no real patient names, muted paper texture, 1280x720

### `mg_selection_effect` (motion_graphic)

- Estimated duration: 10.3s
- Can reuse elsewhere: no
- Used in scenes: 11
- Provider: local
- Model: n/a
- Prompt: Analytical graphic: a few cases marked unexplained or recognized, against a much larger field of unreported outcomes and non-recoveries. Label: selection effect. Unexplained is not proven supernatural

### `vid_fatima_crowd` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: no
- Used in scenes: 12
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Historical documentary clip in archival-inspired color: 13 October 1917 at Cova da Iria, Fátima, Portugal. Rural Portuguese crowd in period clothing looking toward a bright sun, wet ground, optical shimmer, conflicting faces. No CGI deity, no Indian setting, no single official miracle image

### `mg_fatima_hypotheses` (motion_graphic)

- Estimated duration: 10.3s
- Can reuse elsewhere: no
- Used in scenes: 12
- Provider: local
- Model: n/a
- Prompt: Comparison graphic of non-identical witness descriptions plus competing hypotheses: optical effect, expectation, suggestion, perception. Explicit note: no controlled recording

### `img_viewpoint_skeptic` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 13
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Quiet study still: an Indian investigator or academic at a desk with notes and natural-explanation diagrams, contemporary Indian study or university office, cool daylight, everyday clothing, respectful rather than sarcastic, 1280x720

### `img_viewpoint_faith` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: no
- Used in scenes: 13
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Respectful still of a quiet contemporary Indian home prayer space, dust in window light, closed book, an Indian listener in silhouette. Modest and everyday, no grand temple, dignity, no caricature, 1280x720

### `img_viewpoint_agnostic` (generated_image)

- Estimated duration: 1.0s
- Can reuse elsewhere: yes
- Used in scenes: 13
- Provider: leonardo
- Model: phoenix-v1.0
- Prompt: Night landscape still with an Indian person small in frame on an ordinary terrace or open ground, looking at an uncertain sky. Humble, unresolved, photoreal 1280x720

### `vid_closing_reflection` (generated_video)

- Estimated duration: 8.0s
- Can reuse elsewhere: no
- Used in scenes: 14
- Provider: leonardo
- Model: motion_2.0-fast
- Prompt: Poetic documentary clip: slow pullback from a thoughtful Indian face into a wide ambiguous landscape of light and shadow. Could be an extraordinary event or a mind seeking meaning. Quiet, unresolved, no confirmed miracle, no temple spectacle

### `txt_open_question` (text_overlay)

- Estimated duration: 13.4s
- Can reuse elsewhere: no
- Used in scenes: 14
- Provider: local
- Model: n/a
- Prompt: Final Hindi card: 'क्या हमने अलौकिक शक्ति देखी थी, या अपने दिमाग को एक अनोखी घटना का अर्थ देते हुए देखा?' Slow fade to black

## Scene-by-scene plan

### Scene 1: चमत्कार या कुछ और?

- ID: `hook`
- Narration: 0:00–0:43 (42.6s)
- Mood: mysterious, curious, restrained
- Scene transition: fade_from_black
- Strategy: Montage of two stills and one motion beat, then a title question overlay.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_hospital_corridor` | generated_image | 0:00–0:12 | 12.0s | slow_push_in | fade_from_black | yes |
| `vid_hook_ambiguous_light` | generated_video | 0:12–0:26 | 14.0s | slow_push_in | cross_dissolve | yes |
| `img_prayer_uncertainty` | generated_image | 0:26–0:43 | 16.6s | ken_burns | cross_dissolve | yes |
| `txt_hook_question` | text_overlay | 0:36–0:43 | 6.6s | none | cross_dissolve | no |

- **img_hospital_corridor:** Photoreal documentary still: empty contemporary Indian hospital corridor at dusk, one vacant bed visible through an open door, muted teal and warm practical lights, no miracle glow, no identifiable patient, cinematic 1280x720
- **vid_hook_ambiguous_light:** Cinematic documentary clip of a contemporary Indian crowd of mixed ages in everyday clothing looking toward an indistinct glow in the distance. Light remains ambiguous, not a confirmed apparition. Soft handheld drift, muted gold and blue, realistic Indian faces, no traditional costume spectacle, no text, no logos
- **img_prayer_uncertainty:** Close documentary still of adult Indian hands in quiet prayer, face partly out of frame, ordinary contemporary indoor light, uncertainty rather than ecstasy, no temple or religious symbol centered as proof, photoreal, 1280x720
- **txt_hook_question:** Minimal Hindi title card over a darkened still: 'क्या हर अनोखी घटना चमत्कार होती है?' Clean sans-serif, slow fade, no spectacle

### Scene 2: घटना, रिपोर्ट और व्याख्या

- ID: `interpretation`
- Narration: 0:43–1:41 (58.1s)
- Mood: analytical, open-minded
- Scene transition: cross_dissolve
- Strategy: Establishing observers still, then a three-question evidence graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_observers_ambiguous_event` | generated_image | 0:43–1:01 | 18.0s | pan_right | cross_dissolve | yes |
| `mg_three_questions` | motion_graphic | 1:01–1:41 | 40.1s | subtle_parallax | graphic_wipe | no |

- **img_observers_ambiguous_event:** Wide documentary still: several Indian civilians of different ages in everyday clothing observing the same ambiguous outdoor event in an ordinary neighborhood, mixed expressions, faint abstract cultural motifs without naming a religion or showing a temple, overcast light, 1280x720
- **mg_three_questions:** Editorial motion graphic with three sequential cards in Hindi/English: 1 unusual event, 2 accurate report, 3 supernatural cause. Neutral evidence board, no miracle imagery, calm kinetic type

### Scene 3: दिमाग और एजेंसी डिटेक्शन

- ID: `agency_detection`
- Narration: 1:41–2:06 (24.9s)
- Mood: tense but scientific
- Scene transition: sound_bridge
- Strategy: One generated night interior clip; motion is the idea.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `vid_agency_night` | generated_video | 1:41–2:06 | 24.9s | slow_push_in | sound_bridge | no |

- **vid_agency_night:** Nighttime interior documentary clip: an Indian person in an ordinary contemporary Indian home reacts to an unclear sound, curtain shifts, shadows move, no ghost or figure is revealed. Natural low light, subtle tension, photoreal, single continuous take feeling

### Scene 4: अस्पष्ट चीजों में पैटर्न

- ID: `apophenia`
- Narration: 2:06–2:26 (20.5s)
- Mood: wondering, perceptual, ambiguous
- Scene transition: morph_cut
- Strategy: One cloud-pattern clip held under the full explanation.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `vid_apophenia_clouds` | generated_video | 2:06–2:26 | 20.5s | tilt_up | morph_cut | no |

- **vid_apophenia_clouds:** Time-lapse documentary clip of ordinary monsoon clouds in which a face-like pattern briefly appears and dissolves back into randomness. No divine figure, restrained wonder, photoreal sky

### Scene 5: कन्फर्मेशन बायस

- ID: `confirmation_bias`
- Narration: 2:26–2:55 (28.8s)
- Mood: clear, reflective, investigative
- Scene transition: graphic_wipe
- Strategy: Reuse the prayer plate, then a memory-board motion graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `reuse_img_prayer_uncertainty_146` | reuse | 2:26–2:34 | 7.9s | slow_push_in | graphic_wipe | img_prayer_uncertainty |
| `mg_confirmation_bias` | motion_graphic | 2:34–2:55 | 20.8s | slow_push_in | graphic_wipe | no |

- **reuse_img_prayer_uncertainty_146:** Reuse the prayer still as a memory plate while narration introduces confirmation bias.
- **mg_confirmation_bias:** Motion graphic memory board: one vividly highlighted 'answered' prayer versus many faded unanswered entries; a prediction label is rewritten after an event. Neutral documentary type, no endorsement of any faith

### Scene 6: याददाश्त कैमरा नहीं है

- ID: `memory`
- Narration: 2:55–3:21 (26.0s)
- Mood: intimate, thoughtful, psychologically subtle
- Scene transition: soft_dissolve
- Strategy: One generated clip of a reconstructed recollection.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `vid_memory_reconstruction` | generated_video | 2:55–3:21 | 26.0s | slow_push_in | soft_dissolve | no |

- **vid_memory_reconstruction:** Intimate documentary clip of an Indian person recalling an intense event while the remembered image subtly restitches: a detail shifts, a blank is filled by a later explanation. Ordinary contemporary room, photoreal, not horror, confidence separated from accuracy

### Scene 7: अर्थ, उम्मीद और सामाजिक असर

- ID: `meaning_and_social_influence`
- Narration: 3:21–4:28 (67.0s)
- Mood: empathetic, humane, contemplative
- Scene transition: cross_dissolve
- Strategy: Three stills at topic shifts: intensity, hope, social spread.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_vivid_experience` | generated_image | 3:21–3:41 | 20.0s | slow_push_in | cross_dissolve | no |
| `img_grief_and_hope` | generated_image | 3:41–4:03 | 22.0s | ken_burns | cross_dissolve | yes |
| `img_story_transmission` | generated_image | 4:03–4:28 | 25.0s | pan_left | cross_dissolve | no |

- **img_vivid_experience:** Close documentary portrait of an Indian adult after an intense personal experience, eyes wet, ordinary contemporary Indian room, earthly lighting, everyday clothing, no supernatural proof in frame, 1280x720
- **img_grief_and_hope:** Respectful still of a contemporary Indian hospital waiting area at dawn: two Indian family members holding hands, empty chair, window light, no staged miracle recovery, photoreal 1280x720
- **img_story_transmission:** Documentary still of an Indian family conversation around a table with a book and a muted television in the background. Communal storytelling in a contemporary Indian home, everyday clothing, no ridicule, warm practical light, 1280x720

### Scene 8: विज्ञान किन सवालों से शुरू करता है?

- ID: `scientific_framework`
- Narration: 4:28–5:11 (43.2s)
- Mood: methodical, balanced, inquisitive
- Scene transition: match_cut
- Strategy: Lab establishing still, then criteria motion graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_science_lab_board` | generated_image | 4:28–4:42 | 14.1s | slow_push_in | match_cut | yes |
| `mg_science_criteria` | motion_graphic | 4:42–5:11 | 29.1s | subtle_parallax | match_cut | no |

- **img_science_lab_board:** Clean modern research-room still: evidence board, notebooks, and instruments, no people in identifiable close-up, cool daylight, documentary 1280x720
- **mg_science_criteria:** Motion graphic of scientific tests for a claim: clear event, independent evidence, reduced error/deception, repeatability. A final panel remains blank for an untestable supernatural cause without a prediction

### Scene 9: STEP ट्रायल

- ID: `step_trial`
- Narration: 5:11–5:54 (42.6s)
- Mood: clinical, precise, balanced
- Scene transition: clean_cut
- Strategy: Reuse hospital plate, then study-design motion graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `reuse_img_hospital_corridor_311` | reuse | 5:11–5:21 | 9.9s | slow_pull_out | clean_cut | img_hospital_corridor |
| `mg_step_trial` | motion_graphic | 5:21–5:54 | 32.7s | subtle_parallax | clean_cut | no |

- **reuse_img_hospital_corridor_311:** Reuse the hospital corridor as a clinical establishing plate for the STEP trial.
- **mg_step_trial:** Neutral reconstruction of the STEP trial: randomized groups, intercessory prayer assignment, heart-bypass recovery, 2006 American Heart Journal. Show complication comparison without a universal conclusion about all prayer

### Scene 10: हर सुधार चमत्कार नहीं

- ID: `medical_recovery`
- Narration: 5:54–6:18 (24.9s)
- Mood: educational, cautious, grounded
- Scene transition: data_wipe
- Strategy: Single educational timeline graphic for natural explanations.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `mg_medical_recovery` | motion_graphic | 5:54–6:18 | 24.9s | pan_right | data_wipe | no |

- **mg_medical_recovery:** Medical timeline motion graphic: fluctuating illness, delayed treatment effect, uncertain diagnosis, regression to the mean, placebo, incomplete records, and success-case selection. No invented patient or disease

### Scene 11: लूर्द के हीलिंग रिकॉर्ड

- ID: `lourdes`
- Narration: 6:18–6:48 (29.3s)
- Mood: respectful, archival, questioning
- Scene transition: page_turn
- Strategy: Pilgrim still, archival still, then selection-effect graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_lourdes_pilgrims` | generated_image | 6:18–6:29 | 10.0s | pan_right | page_turn | no |
| `img_lourdes_records` | generated_image | 6:29–6:38 | 9.0s | ken_burns | page_turn | no |
| `mg_selection_effect` | motion_graphic | 6:38–6:48 | 10.3s | subtle_parallax | graphic_wipe | no |

- **img_lourdes_pilgrims:** Respectful wide still of a Catholic pilgrimage crowd at Lourdes in southwestern France: rain, candles, Pyrenees-town shrine architecture, historically European pilgrims. Inspired by Lourdes without copying a copyrighted photograph. No instant miraculous cure shown as fact, 1280x720
- **img_lourdes_records:** Archival-style still of medical review folders and annotated pages on a wooden desk in a Lourdes medical-bureau setting. Fictionalized French/European documents, no real patient names, muted paper texture, 1280x720
- **mg_selection_effect:** Analytical graphic: a few cases marked unexplained or recognized, against a much larger field of unreported outcomes and non-recoveries. Label: selection effect. Unexplained is not proven supernatural

### Scene 12: फातिमा और ‘मिरेकल ऑफ द सन’

- ID: `fatima`
- Narration: 6:48–7:12 (24.3s)
- Mood: historical, atmospheric, uncertain
- Scene transition: archival_flicker
- Strategy: One atmospheric crowd clip, then competing-hypothesis graphic.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `vid_fatima_crowd` | generated_video | 6:48–7:02 | 14.0s | tilt_up | archival_flicker | no |
| `mg_fatima_hypotheses` | motion_graphic | 7:02–7:12 | 10.3s | subtle_parallax | archival_flicker | no |

- **vid_fatima_crowd:** Historical documentary clip in archival-inspired color: 13 October 1917 at Cova da Iria, Fátima, Portugal. Rural Portuguese crowd in period clothing looking toward a bright sun, wet ground, optical shimmer, conflicting faces. No CGI deity, no Indian setting, no single official miracle image
- **mg_fatima_hypotheses:** Comparison graphic of non-identical witness descriptions plus competing hypotheses: optical effect, expectation, suggestion, perception. Explicit note: no controlled recording

### Scene 13: तीन ईमानदार दृष्टिकोण

- ID: `competing_viewpoints`
- Narration: 7:12–8:04 (52.0s)
- Mood: balanced, respectful, intellectually open
- Scene transition: three_way_dissolve
- Strategy: Three portrait stills, one per honest position.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `img_viewpoint_skeptic` | generated_image | 7:12–7:29 | 17.0s | slow_push_in | three_way_dissolve | no |
| `img_viewpoint_faith` | generated_image | 7:29–7:46 | 17.0s | ken_burns | cross_dissolve | no |
| `img_viewpoint_agnostic` | generated_image | 7:46–8:04 | 18.0s | slow_pull_out | cross_dissolve | yes |

- **img_viewpoint_skeptic:** Quiet study still: an Indian investigator or academic at a desk with notes and natural-explanation diagrams, contemporary Indian study or university office, cool daylight, everyday clothing, respectful rather than sarcastic, 1280x720
- **img_viewpoint_faith:** Respectful still of a quiet contemporary Indian home prayer space, dust in window light, closed book, an Indian listener in silhouette. Modest and everyday, no grand temple, dignity, no caricature, 1280x720
- **img_viewpoint_agnostic:** Night landscape still with an Indian person small in frame on an ordinary terrace or open ground, looking at an uncertain sky. Humble, unresolved, photoreal 1280x720

### Scene 14: रहस्य कहाँ है?

- ID: `open_question`
- Narration: 8:04–8:40 (35.4s)
- Mood: poetic, reflective, unresolved
- Scene transition: fade_to_black
- Strategy: Generated reflective pullback, reused opening light, final question card.

| Asset | Type | Time | Duration | Camera | Transition | Reuse |
|---|---|---|---:|---|---|---|
| `vid_closing_reflection` | generated_video | 8:04–8:26 | 22.0s | slow_pull_out | fade_to_black | no |
| `reuse_vid_hook_ambiguous_light_506` | reuse | 8:26–8:40 | 13.4s | hold | cross_dissolve | vid_hook_ambiguous_light |
| `txt_open_question` | text_overlay | 8:26–8:40 | 13.4s | none | fade_to_black | no |

- **vid_closing_reflection:** Poetic documentary clip: slow pullback from a thoughtful Indian face into a wide ambiguous landscape of light and shadow. Could be an extraordinary event or a mind seeking meaning. Quiet, unresolved, no confirmed miracle, no temple spectacle
- **reuse_vid_hook_ambiguous_light_506:** Return to the opening ambiguous light as the final question lands.
- **txt_open_question:** Final Hindi card: 'क्या हमने अलौकिक शक्ति देखी थी, या अपने दिमाग को एक अनोखी घटना का अर्थ देते हुए देखा?' Slow fade to black

## Notes

- Optimized from the existing scene plan without changing narration timings.
- Generated video is reserved for moments where motion carries the idea.
- Stills use Ken Burns/parallax in assembly. Motion graphics cover concepts and data.
- Each generated_image asset is one Leonardo Phoenix 1.0 FAST still.
- Each generated_video asset is one Leonardo Motion 2.0 Fast clip (tested RESOLUTION_480).
- Motion graphics and text overlays are local FFmpeg/Python jobs, not Leonardo/Runway.
- Runway remains a fallback provider in code but is not used for this production plan.
- No paid visual generation was performed while creating this plan.
- Human-subject prompts use Indian context where narration calls for people; Lourdes and Fatima keep their European historical settings; science/psychology graphics stay conceptual.
