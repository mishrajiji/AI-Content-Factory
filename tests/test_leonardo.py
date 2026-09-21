import os
import sys
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import VideoGenerationConfig, load_video_generation_config
from services.video_generation import (
    InsufficientQuotaError,
    LeonardoProvider,
    VideoGenerationDisabledError,
    VideoGenerationRequest,
    get_provider,
    parse_account_status,
)


def _config(**overrides) -> VideoGenerationConfig:
    values = dict(
        enabled=False,
        provider="leonardo",
        api_key=None,
        api_base_url="https://cloud.leonardo.ai/api/rest/v2",
        api_version="",
        model_id="phoenix-v1.0",
        ratio="1280:720",
        clip_duration_seconds=5,
        width=1280,
        height=720,
        fps=24,
        user_api_base_url="https://cloud.leonardo.ai/api/rest/v1",
        image_mode="FAST",
        style_id="a5632c7c-ddbb-4e2f-ba34-8456ab3ac436",
    )
    values.update(overrides)
    return VideoGenerationConfig(**values)


class LeonardoConfigTests(unittest.TestCase):
    def test_leonardo_api_key_is_loaded_when_provider_is_leonardo(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "leonardo",
            "LEONARDO_API_KEY": "test-leonardo-key",
            "VIDEO_GENERATION_ENABLED": "false",
            "LEONARDO_MODEL_ID": "phoenix-v1.0",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            config = load_video_generation_config()
        self.assertEqual(config.provider, "leonardo")
        self.assertEqual(config.api_key, "test-leonardo-key")
        self.assertFalse(config.enabled)
        self.assertEqual(config.api_base_url, "https://cloud.leonardo.ai/api/rest/v2")
        self.assertEqual(config.model_id, "phoenix-v1.0")

    def test_runway_key_is_not_used_as_leonardo_secret(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "leonardo",
            "RUNWAY_API_KEY": "runway-only",
            "LEONARDO_API_KEY": "",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ["LEONARDO_API_KEY"] = ""
            config = load_video_generation_config()
        self.assertIsNone(config.api_key)


class LeonardoAuthAndQuotaTests(unittest.TestCase):
    def test_missing_api_key_is_named(self):
        with mock.patch.dict(os.environ, {"LEONARDO_API_KEY": ""}, clear=False):
            provider = LeonardoProvider(_config(api_key=None))
            with self.assertRaisesRegex(Exception, "LEONARDO_API_KEY"):
                provider.get_account_status()

    def test_does_not_reuse_a_runway_key(self):
        with mock.patch.dict(os.environ, {"LEONARDO_API_KEY": ""}, clear=False):
            provider = LeonardoProvider(_config(provider="runway", api_key="runway-secret"))
            self.assertFalse(provider.is_configured())
            with self.assertRaisesRegex(Exception, "LEONARDO_API_KEY"):
                provider.get_account_status()

    def test_web_tokens_are_not_treated_as_api_credit(self):
        status = parse_account_status(
            {
                "user_details": [
                    {
                        "subscriptionTokens": 150,
                        "paidTokens": 0,
                        "apiPaidTokens": 0,
                        "apiSubscriptionTokens": 0,
                        "apiConcurrencySlots": 0,
                    }
                ]
            }
        )
        self.assertTrue(status.authenticated)
        self.assertEqual(status.web_subscription_tokens, 150)
        self.assertFalse(status.has_usable_api_balance())
        self.assertFalse(status.image_generation_without_payment())
        self.assertFalse(status.video_generation_without_payment())

    def test_api_paid_tokens_count_as_usable_balance(self):
        status = parse_account_status(
            {
                "user_details": [
                    {
                        "subscriptionTokens": 0,
                        "apiPaidTokens": 5.0,
                        "apiSubscriptionTokens": 0,
                        "apiConcurrencySlots": 5,
                    }
                ]
            }
        )
        self.assertTrue(status.has_usable_api_balance())
        self.assertTrue(status.image_generation_without_payment())
        self.assertTrue(status.video_generation_without_payment())

    def test_generate_still_stops_when_api_balance_is_zero(self):
        provider = LeonardoProvider(_config(enabled=False, api_key="x"))
        provider.get_account_status = mock.Mock(
            return_value=parse_account_status(
                {
                    "user_details": [
                        {
                            "subscriptionTokens": 150,
                            "apiPaidTokens": 0,
                            "apiSubscriptionTokens": 0,
                        }
                    ]
                }
            )
        )
        provider._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
        with self.assertRaises(InsufficientQuotaError):
            provider.generate_still_if_free("prompt", ROOT / "content/output/video/assets/x.png")
        provider._http.assert_not_called()


class LeonardoPayloadTests(unittest.TestCase):
    def test_image_payload_uses_current_v2_phoenix_fields(self):
        provider = LeonardoProvider(_config(api_key="x"))
        payload = provider.build_image_payload("A documentary corridor at dusk")
        self.assertEqual(payload["model"], "phoenix-v1.0")
        self.assertFalse(payload["public"])
        self.assertEqual(payload["parameters"]["width"], 1280)
        self.assertEqual(payload["parameters"]["height"], 720)
        self.assertEqual(payload["parameters"]["quantity"], 1)
        self.assertEqual(payload["parameters"]["mode"], "FAST")
        self.assertNotIn("api_key", payload)
        self.assertNotIn("Authorization", payload)
        self.assertIn("prompt", payload["parameters"])

    def test_motion_payload_is_image_to_video_ready(self):
        provider = LeonardoProvider(_config(api_key="x"))
        payload = provider.build_request_payload(
            VideoGenerationRequest(
                scene_number=1,
                prompt="Soft handheld drift toward an ambiguous light",
                duration_seconds=5,
                ratio="1280:720",
                model="motion_2.0-fast",
                kind="image_to_video",
                image_uri="generated-image-id",
            )
        )
        self.assertEqual(payload["model"], "motion_2.0-fast")
        self.assertEqual(payload["parameters"]["mode"], "RESOLUTION_480")
        self.assertEqual(payload["parameters"]["width"], 832)
        self.assertEqual(payload["parameters"]["height"], 480)
        self.assertEqual(payload["parameters"]["quantity"], 1)
        self.assertEqual(payload["parameters"]["prompt_enhance"], "OFF")
        self.assertEqual(
            payload["parameters"]["guidances"]["start_frame"][0]["image"]["id"],
            "generated-image-id",
        )
        self.assertEqual(
            payload["parameters"]["guidances"]["start_frame"][0]["image"]["type"],
            "GENERATED",
        )

    def test_generate_motion_stops_when_api_balance_is_zero(self):
        provider = LeonardoProvider(_config(enabled=False, api_key="x"))
        provider.get_account_status = mock.Mock(
            return_value=parse_account_status(
                {
                    "user_details": [
                        {
                            "subscriptionTokens": 150,
                            "apiPaidTokens": 0,
                            "apiSubscriptionTokens": 0,
                        }
                    ]
                }
            )
        )
        provider._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
        with self.assertRaises(InsufficientQuotaError):
            provider.generate_motion_if_free(
                VideoGenerationRequest(
                    scene_number=1,
                    prompt="Soft camera push-in",
                    duration_seconds=5,
                    ratio="832:480",
                    model="motion_2.0-fast",
                    kind="image_to_video",
                    image_uri="generated-image-id",
                ),
                ROOT / "content/output/video/assets/x.mp4",
            )
        provider._http.assert_not_called()

    def test_submit_is_blocked_when_generation_is_disabled(self):
        provider = LeonardoProvider(_config(enabled=False, api_key="present"))
        provider._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
        with self.assertRaises(VideoGenerationDisabledError):
            provider.submit(
                VideoGenerationRequest(
                    scene_number=1,
                    prompt="prompt",
                    duration_seconds=5,
                    ratio="1280:720",
                    model="phoenix-v1.0",
                    kind="text_to_image",
                )
            )
        provider._http.assert_not_called()

    def test_poll_maps_completed_image_url(self):
        provider = LeonardoProvider(_config(api_key="x"))
        provider._request_json = mock.Mock(
            return_value={
                "generations_by_pk": {
                    "id": "gen-1",
                    "status": "COMPLETE",
                    "generated_images": [{"id": "img-1", "url": "https://cdn.example/img.jpg"}],
                }
            }
        )
        task = provider.poll("gen-1")
        self.assertEqual(task.status, "COMPLETE")
        self.assertEqual(task.output_url, "https://cdn.example/img.jpg")
        self.assertIsNone(task.error)

    def test_get_provider_accepts_leonardo(self):
        provider = get_provider("leonardo", config=_config())
        self.assertEqual(provider.name, "leonardo")

    def test_get_provider_still_accepts_runway_fallback(self):
        from services.video_generation.runway import RunwayProvider

        provider = get_provider("runway", config=_config(provider="runway"))
        self.assertIsInstance(provider, RunwayProvider)

    def test_production_budget_blocks_when_estimate_exceeds_balance(self):
        provider = LeonardoProvider(_config(enabled=True, api_key="x"))
        provider.estimate_image_cost = mock.Mock(return_value=None)
        provider.estimate_motion_video_cost = mock.Mock(return_value=None)
        account = parse_account_status(
            {
                "user_details": [
                    {
                        "apiPaidTokens": 50,
                        "apiSubscriptionTokens": 0,
                    }
                ]
            }
        )
        with self.assertRaises(InsufficientQuotaError):
            provider.require_production_budget(
                image_count=12,
                motion_count=6,
                local_asset_count=9,
                account=account,
            )
        provider._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
        with self.assertRaises(InsufficientQuotaError):
            provider.require_production_budget(
                image_count=12,
                motion_count=6,
                account=account,
            )
        provider._http.assert_not_called()

    def test_production_budget_allows_when_balance_covers_observed_costs(self):
        provider = LeonardoProvider(_config(enabled=False, api_key="x"))
        provider.estimate_image_cost = mock.Mock(return_value=None)
        provider.estimate_motion_video_cost = mock.Mock(return_value=None)
        account = parse_account_status(
            {
                "user_details": [
                    {
                        "apiPaidTokens": 3265,
                        "apiSubscriptionTokens": 0,
                    }
                ]
            }
        )
        check = provider.check_production_budget(
            image_count=12,
            motion_count=6,
            local_asset_count=9,
            account=account,
        )
        self.assertTrue(check.sufficient)
        self.assertEqual(check.estimate.estimated_api_tokens, 12 * 10 + 6 * 70)
        self.assertAlmostEqual(check.estimate.estimated_dollars, 12 * 0.015 + 6 * 0.1047)
        self.assertTrue(check.estimate.calculable)


if __name__ == "__main__":
    unittest.main()
