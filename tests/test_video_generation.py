import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import VideoGenerationConfig
from services.scene_plan import plan_scenes_locally
from services.video_generation import (
    InsufficientQuotaError,
    RunwayProvider,
    VideoGenerationDisabledError,
    VideoGenerationRequest,
    generate_production_visuals,
    generate_visuals,
    get_provider,
    parse_account_status,
    plan_generation_jobs,
    plan_production_jobs,
)


V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"


def _config(**overrides) -> VideoGenerationConfig:
    values = dict(
        enabled=False,
        provider="runway",
        api_key=None,
        api_base_url="https://api.dev.runwayml.com",
        api_version="2024-11-06",
        model_id="gen4.5",
        ratio="1280:720",
        clip_duration_seconds=5,
        width=1280,
        height=720,
        fps=24,
    )
    values.update(overrides)
    return VideoGenerationConfig(**values)


class RunwayProviderBoundaryTests(unittest.TestCase):
    def test_submit_is_blocked_when_generation_is_disabled(self):
        provider = RunwayProvider(_config(enabled=False, api_key="present-but-must-not-be-used"))
        request = VideoGenerationRequest(
            scene_number=1,
            prompt="A documentary corridor at night",
            duration_seconds=5,
            ratio="1280:720",
            model="gen4.5",
        )
        with self.assertRaises(VideoGenerationDisabledError):
            provider.submit(request)

    def test_submit_requires_runway_api_key_name_when_enabled(self):
        provider = RunwayProvider(_config(enabled=True, api_key=None))
        request = VideoGenerationRequest(
            scene_number=1,
            prompt="A documentary corridor at night",
            duration_seconds=5,
            ratio="1280:720",
            model="gen4.5",
        )
        with self.assertRaisesRegex(Exception, "RUNWAY_API_KEY"):
            provider.submit(request)

    def test_payload_matches_documented_text_to_video_fields(self):
        provider = RunwayProvider(_config(enabled=True, api_key="x"))
        request = VideoGenerationRequest(
            scene_number=2,
            prompt="Crowd looking at a bright sky, ambiguous optical shimmer",
            duration_seconds=5,
            ratio="1280:720",
            model="gen4.5",
        )
        payload = provider.build_request_payload(request)
        self.assertEqual(payload["model"], "gen4.5")
        self.assertEqual(payload["ratio"], "1280:720")
        self.assertEqual(payload["duration"], 5)
        self.assertIn("promptText", payload)
        self.assertNotIn("api_key", payload)
        self.assertLessEqual(len(payload["promptText"]), 1000)

    def test_http_is_not_called_when_disabled(self):
        provider = RunwayProvider(_config(enabled=False, api_key="x"))
        provider._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
        with self.assertRaises(VideoGenerationDisabledError):
            provider.submit(
                VideoGenerationRequest(
                    scene_number=1,
                    prompt="prompt",
                    duration_seconds=5,
                    ratio="1280:720",
                    model="gen4.5",
                )
            )
        provider._http.assert_not_called()


class GenerationJobPlanningTests(unittest.TestCase):
    def test_jobs_are_planned_without_calling_provider(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="audio.mp3",
            audio_duration_seconds=519.60,
        )
        jobs = plan_generation_jobs(plan, config=_config())
        self.assertGreater(len(jobs), 0)
        self.assertTrue(all(job.request.kind == "text_to_video" for job in jobs))
        generated_scenes = [scene for scene in plan.scenes if scene.requirements.generated_video]
        self.assertGreaterEqual(len(jobs), len(generated_scenes))

    def test_generate_visuals_refuses_when_disabled(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="audio.mp3",
            audio_duration_seconds=519.60,
        )
        with self.assertRaises(VideoGenerationDisabledError):
            generate_visuals(plan, output_dir=ROOT / "content/output/video/assets", config=_config())

    def test_unknown_provider_is_rejected(self):
        with self.assertRaises(VideoGenerationDisabledError):
            get_provider("invented", config=_config(provider="invented"))

    def test_leonardo_is_the_default_provider(self):
        from services.video_generation.leonardo import LeonardoProvider

        provider = get_provider(config=_config(provider="leonardo"))
        self.assertIsInstance(provider, LeonardoProvider)

    def test_production_jobs_map_images_and_motion_without_calling_api(self):
        from services.production_plan import optimize_scene_plan
        from services.scene_plan import load_scene_plan

        scene_plan = load_scene_plan(
            ROOT / "content/output/video/miracles_supernatural_scene_plan.json"
        )
        plan = optimize_scene_plan(scene_plan, source_scene_plan=str(scene_plan))
        jobs = plan_production_jobs(plan, config=_config(provider="leonardo"))
        kinds = {job.request.kind for job in jobs}
        models = {job.request.model for job in jobs}
        self.assertEqual(kinds, {"text_to_image", "motion"})
        self.assertIn("phoenix-v1.0", models)
        self.assertIn("motion_2.0-fast", models)
        self.assertEqual(len(jobs), plan.totals.generated_image_count + plan.totals.generated_video_count)

    def test_generate_production_visuals_refuses_when_disabled(self):
        from services.production_plan import optimize_scene_plan
        from services.scene_plan import load_scene_plan

        scene_plan = load_scene_plan(
            ROOT / "content/output/video/miracles_supernatural_scene_plan.json"
        )
        plan = optimize_scene_plan(
            scene_plan,
            source_scene_plan=str(
                ROOT / "content/output/video/miracles_supernatural_scene_plan.json"
            ),
        )
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(VideoGenerationDisabledError):
                generate_production_visuals(
                    plan,
                    output_dir=Path(tmp),
                    config=_config(provider="leonardo", enabled=False),
                )

    def test_generate_production_visuals_stops_when_budget_is_insufficient(self):
        from services.production_plan import optimize_scene_plan
        from services.scene_plan import load_scene_plan
        from services.video_generation.leonardo import LeonardoProvider

        scene_plan = load_scene_plan(
            ROOT / "content/output/video/miracles_supernatural_scene_plan.json"
        )
        plan = optimize_scene_plan(
            scene_plan,
            source_scene_plan=str(ROOT / "content/output/video/miracles_supernatural_scene_plan.json"),
        )
        provider = LeonardoProvider(_config(provider="leonardo", enabled=True, api_key="x"))
        provider.estimate_image_cost = mock.Mock(return_value=None)
        provider.estimate_motion_video_cost = mock.Mock(return_value=None)
        provider.get_account_status = mock.Mock(
            return_value=parse_account_status(
                {"user_details": [{"apiPaidTokens": 10, "apiSubscriptionTokens": 0}]}
            )
        )
        provider.submit = mock.Mock(side_effect=AssertionError("submit must not run"))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(InsufficientQuotaError):
                generate_production_visuals(
                    plan,
                    output_dir=Path(tmp),
                    provider=provider,
                    config=_config(provider="leonardo", enabled=True, api_key="x"),
                )
        provider.submit.assert_not_called()


if __name__ == "__main__":
    unittest.main()
