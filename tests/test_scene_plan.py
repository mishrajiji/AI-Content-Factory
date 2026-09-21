import json
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.scene_plan import (
    ScenePlanError,
    VISUAL_TYPES,
    allocate_scene_timings,
    infer_local_scene_drafts,
    load_scene_plan,
    parse_llm_scene_drafts,
    parse_scene_plan,
    plan_scenes_locally,
    save_scene_plan,
    split_spoken_paragraphs,
)


V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"
AUDIO_DURATION = 519.60


class ScenePlanSchemaTests(unittest.TestCase):
    def test_visual_types_match_pipeline_contract(self):
        self.assertEqual(
            VISUAL_TYPES,
            (
                "generated_video",
                "generated_image",
                "stock_footage",
                "text_motion_graphics",
                "combination",
            ),
        )

    def test_invalid_visual_type_is_rejected(self):
        with self.assertRaises(ScenePlanError):
            parse_llm_scene_drafts(
                {
                    "scenes": [
                        {
                            "id": "hook",
                            "title": "Hook",
                            "narration_section": "hook",
                            "paragraph_indexes": [0],
                            "visual_type": "random_equal_slice",
                            "visual_description": "x",
                        }
                    ]
                },
                paragraph_count=1,
            )


class ScenePlanTimingTests(unittest.TestCase):
    def test_timings_follow_word_counts_not_equal_slices(self):
        paragraphs = [
            "short hook",
            "this second scene has many more spoken words than the first one did",
            "end",
        ]
        drafts = parse_llm_scene_drafts(
            {
                "scenes": [
                    {
                        "id": "hook",
                        "title": "Hook",
                        "narration_section": "hook",
                        "paragraph_indexes": [0],
                        "visual_type": "generated_video",
                        "visual_description": "hook visual",
                    },
                    {
                        "id": "body",
                        "title": "Body",
                        "narration_section": "body",
                        "paragraph_indexes": [1],
                        "visual_type": "stock_footage",
                        "visual_description": "body visual",
                    },
                    {
                        "id": "close",
                        "title": "Close",
                        "narration_section": "close",
                        "paragraph_indexes": [2],
                        "visual_type": "text_motion_graphics",
                        "visual_description": "close visual",
                    },
                ]
            },
            paragraph_count=3,
        )
        timed = allocate_scene_timings(drafts, paragraphs, 100.0)
        durations = [item[3] for item in timed]
        self.assertAlmostEqual(sum(durations), 100.0, places=2)
        self.assertGreater(durations[1], durations[0])
        self.assertGreater(durations[1], durations[2])
        equal_slice = 100.0 / 3
        self.assertNotAlmostEqual(durations[0], equal_slice, places=1)

    def test_llm_drafts_must_use_contiguous_indexes(self):
        with self.assertRaises(ScenePlanError):
            parse_llm_scene_drafts(
                {
                    "scenes": [
                        {
                            "id": "a",
                            "title": "A",
                            "narration_section": "a",
                            "paragraph_indexes": [0, 2],
                            "visual_type": "generated_video",
                            "visual_description": "x",
                        }
                    ]
                },
                paragraph_count=3,
            )


class LocalNarrativePlannerTests(unittest.TestCase):
    def test_v3_script_is_not_split_into_equal_length_scenes(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="content/output/audio/miracles_supernatural_hi_v3.mp3",
            audio_duration_seconds=AUDIO_DURATION,
        )
        plan.validate()
        paragraphs = split_spoken_paragraphs(script)
        covered = [index for scene in plan.scenes for index in scene.paragraph_indexes]
        self.assertEqual(covered, list(range(len(paragraphs))))
        self.assertGreaterEqual(len(plan.scenes), 8)
        self.assertLessEqual(len(plan.scenes), 22)
        durations = [scene.duration_seconds for scene in plan.scenes]
        self.assertAlmostEqual(sum(durations), AUDIO_DURATION, places=1)
        self.assertGreater(max(durations) - min(durations), 5)
        ids = [scene.id for scene in plan.scenes]
        self.assertIn("hook", ids)
        self.assertTrue(any("step" in item for item in ids))
        self.assertTrue(any("lourdes" in item for item in ids))
        self.assertTrue(any("fatima" in item for item in ids))
        self.assertTrue(any("closing" in item for item in ids))
        self.assertNotIn("himalayan", " ".join(ids))
        self.assertNotIn("g_tummo", " ".join(ids))
        self.assertEqual(plan.scenes[0].start_seconds, 0)
        self.assertAlmostEqual(plan.scenes[-1].end_seconds, AUDIO_DURATION, places=2)
        for scene in plan.scenes:
            self.assertIn(scene.visual_type, VISUAL_TYPES)
            self.assertTrue(scene.visual_description)
            self.assertTrue(scene.camera)
            self.assertTrue(scene.mood)
            self.assertTrue(scene.transition)

    def test_roundtrip_json_validates(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="audio.mp3",
            audio_duration_seconds=AUDIO_DURATION,
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            save_scene_plan(plan, path)
            loaded = load_scene_plan(path)
        self.assertEqual(loaded.planner, "local-narrative")
        self.assertEqual(len(loaded.scenes), len(plan.scenes))
        self.assertEqual(loaded.scenes[0].title, plan.scenes[0].title)

    def test_empty_script_fails(self):
        with self.assertRaises(ScenePlanError):
            plan_scenes_locally(
                "   \n\n",
                source_script="x.md",
                source_audio="a.mp3",
                audio_duration_seconds=10,
            )

    def test_infer_groups_follow_topic_shifts(self):
        paragraphs = split_spoken_paragraphs(V3_SCRIPT.read_text(encoding="utf-8"))
        drafts = infer_local_scene_drafts(paragraphs)
        self.assertEqual(drafts[0].id, "hook")
        self.assertLess(len(drafts), len(paragraphs))


class ScenePlanParseTests(unittest.TestCase):
    def test_missing_file_raises(self):
        with self.assertRaises(ScenePlanError):
            load_scene_plan(ROOT / "content/output/video/does_not_exist.json")

    def test_invalid_json_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{not-json", encoding="utf-8")
            with self.assertRaises(ScenePlanError):
                load_scene_plan(path)

    def test_gap_in_timeline_fails_validation(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="a.mp3",
            audio_duration_seconds=AUDIO_DURATION,
        )
        payload = json.loads(plan.to_json())
        payload["scenes"][1]["start_seconds"] += 5
        payload["scenes"][1]["duration_seconds"] = (
            payload["scenes"][1]["end_seconds"] - payload["scenes"][1]["start_seconds"]
        )
        with self.assertRaises(ScenePlanError):
            parse_scene_plan(payload)


if __name__ == "__main__":
    unittest.main()
