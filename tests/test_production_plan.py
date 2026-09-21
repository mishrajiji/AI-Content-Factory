import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.production_plan import (
    PRODUCTION_ASSET_TYPES,
    ProductionPlanError,
    TARGET_UNIQUE_ASSET_MAX,
    TARGET_UNIQUE_ASSET_MIN,
    load_production_plan,
    optimize_scene_plan,
    parse_production_plan,
    save_production_plan,
    save_production_plan_markdown,
)
from services.scene_plan import load_scene_plan
from services.video_generation.orchestrator import generate_visuals
from services.video_generation.provider import VideoGenerationDisabledError


SCENE_PLAN_FILE = ROOT / "content/output/video/miracles_supernatural_scene_plan.json"
PRODUCTION_PLAN_FILE = ROOT / "content/output/video/miracles_supernatural_production_plan.json"
PRODUCTION_PLAN_MD = ROOT / "content/output/video/miracles_supernatural_production_plan.md"
SCRIPT_FILE = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"
AUDIO_FILE = ROOT / "content/output/audio/miracles_supernatural_hi_v3.mp3"


class ProductionPlanSchemaTests(unittest.TestCase):
    def test_asset_types_match_pipeline_contract(self):
        self.assertEqual(
            PRODUCTION_ASSET_TYPES,
            (
                "generated_video",
                "generated_image",
                "motion_graphic",
                "text_overlay",
                "reuse",
            ),
        )

    def test_missing_totals_are_rejected(self):
        with self.assertRaises(ProductionPlanError):
            parse_production_plan({"version": 1, "audio_duration_seconds": 10, "scenes": []})

    def test_unknown_asset_type_is_rejected(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        payload = json.loads(plan.to_json())
        payload["assets"][0]["asset_type"] = "stock_footage"
        with self.assertRaises(ProductionPlanError):
            parse_production_plan(payload)

    def test_reuse_without_target_is_rejected(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        payload = json.loads(plan.to_json())
        reuse = next(
            visual
            for scene in payload["scenes"]
            for visual in scene["visual_assets"]
            if visual["asset_type"] == "reuse"
        )
        reuse["reuse_of"] = None
        with self.assertRaises(ProductionPlanError):
            parse_production_plan(payload)


class ProductionPlanOptimizationTests(unittest.TestCase):
    def test_optimizer_preserves_scene_plan_timeline(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        plan.validate(source=scene_plan)
        self.assertEqual(len(plan.scenes), 14)
        self.assertEqual(len(plan.scenes), len(scene_plan.scenes))
        self.assertAlmostEqual(
            plan.audio_duration_seconds, scene_plan.audio_duration_seconds, places=2
        )
        for produced, original in zip(plan.scenes, scene_plan.scenes):
            self.assertEqual(produced.id, original.id)
            self.assertAlmostEqual(produced.start_seconds, original.start_seconds, places=3)
            self.assertAlmostEqual(produced.end_seconds, original.end_seconds, places=3)
            self.assertTrue(produced.visual_assets)
            self.assertTrue(produced.visual_strategy)

    def test_unique_assets_are_in_the_production_target_band(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        self.assertGreaterEqual(plan.totals.total_unique_assets, TARGET_UNIQUE_ASSET_MIN)
        self.assertLessEqual(plan.totals.total_unique_assets, TARGET_UNIQUE_ASSET_MAX)
        original_runway_clips = sum(
            scene.generation.estimated_clip_count for scene in scene_plan.scenes
        )
        self.assertGreaterEqual(original_runway_clips, 90)
        self.assertLess(plan.totals.estimated_leonardo_motion_assets, 15)
        self.assertEqual(
            plan.totals.estimated_leonardo_motion_assets,
            plan.totals.generated_video_count,
        )
        self.assertEqual(plan.totals.estimated_leonardo_image_assets, plan.totals.generated_image_count)
        self.assertEqual(plan.totals.estimated_runway_generated_assets, 0)
        self.assertGreater(plan.totals.generated_image_count, 0)
        self.assertGreater(plan.totals.motion_graphic_count, 0)
        self.assertGreater(plan.totals.reuse_count, 0)

    def test_generated_video_is_reserved_for_high_value_motion(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        video_ids = {asset.id for asset in plan.assets if asset.asset_type == "generated_video"}
        self.assertEqual(
            video_ids,
            {
                "vid_hook_ambiguous_light",
                "vid_agency_night",
                "vid_apophenia_clouds",
                "vid_memory_reconstruction",
                "vid_fatima_crowd",
                "vid_closing_reflection",
            },
        )
        for asset in plan.assets:
            if asset.asset_type == "generated_video":
                self.assertEqual(asset.generation_provider, "leonardo")
                self.assertEqual(asset.generation_model, "motion_2.0-fast")
                self.assertEqual(asset.estimated_duration_seconds, 8.0)
            elif asset.asset_type == "generated_image":
                self.assertEqual(asset.generation_provider, "leonardo")
                self.assertEqual(asset.generation_model, "phoenix-v1.0")
            else:
                self.assertIn(asset.generation_provider, {"local", "none", "ffmpeg"})
                self.assertNotEqual(asset.generation_provider, "runway")

    def test_roundtrip_json_and_markdown(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "plan.json"
            md_path = Path(tmp) / "plan.md"
            save_production_plan(plan, json_path)
            save_production_plan_markdown(plan, md_path)
            loaded = load_production_plan(json_path)
            markdown = md_path.read_text(encoding="utf-8")
        self.assertEqual(loaded.totals.total_unique_assets, plan.totals.total_unique_assets)
        self.assertIn("| Scene | Time | Visual Strategy | Assets | Notes |", markdown)
        self.assertIn("estimated Leonardo Motion 2.0 Fast clips", markdown)

    def test_optimizer_does_not_call_providers_or_require_an_api_key(self):
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        with mock.patch(
            "services.video_generation.runway.RunwayProvider.submit",
            side_effect=AssertionError("Runway must not be called"),
        ), mock.patch(
            "services.video_generation.leonardo.LeonardoProvider.submit",
            side_effect=AssertionError("Leonardo must not be called"),
        ):
            plan = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        self.assertGreater(plan.totals.total_unique_assets, 0)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(VideoGenerationDisabledError):
                generate_visuals(scene_plan, output_dir=Path(tmp))


class SavedProductionPlanTests(unittest.TestCase):
    def test_checked_in_plan_matches_optimizer_and_source_scene_plan(self):
        self.assertTrue(SCENE_PLAN_FILE.exists())
        self.assertTrue(PRODUCTION_PLAN_FILE.exists())
        self.assertTrue(PRODUCTION_PLAN_MD.exists())
        scene_plan = load_scene_plan(SCENE_PLAN_FILE)
        saved = load_production_plan(PRODUCTION_PLAN_FILE)
        rebuilt = optimize_scene_plan(scene_plan, source_scene_plan=str(SCENE_PLAN_FILE))
        saved.validate(source=scene_plan)
        self.assertEqual(saved.totals, rebuilt.totals)
        self.assertEqual(len(saved.scenes), 14)
        self.assertEqual(saved.source_script, scene_plan.source_script)
        self.assertEqual(saved.source_audio, scene_plan.source_audio)
        markdown = PRODUCTION_PLAN_MD.read_text(encoding="utf-8")
        self.assertIn("| Scene | Time | Visual Strategy | Assets | Notes |", markdown)
        self.assertIn(str(saved.totals.total_unique_assets), markdown)

    def test_source_media_files_were_not_replaced(self):
        self.assertTrue(SCRIPT_FILE.exists())
        self.assertTrue(AUDIO_FILE.exists())
        scene_plan = json.loads(SCENE_PLAN_FILE.read_text(encoding="utf-8"))
        self.assertEqual(len(scene_plan["scenes"]), 14)
        self.assertGreaterEqual(
            sum(scene["generation"]["estimated_clip_count"] for scene in scene_plan["scenes"]),
            90,
        )


if __name__ == "__main__":
    unittest.main()
