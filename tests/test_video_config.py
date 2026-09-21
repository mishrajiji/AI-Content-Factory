import os
import sys
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import (
    default_video_assembly_config,
    default_video_generation_config,
    default_video_qa_config,
    load_video_assembly_config,
    load_video_generation_config,
    load_video_qa_config,
)


class VideoConfigDefaultTests(unittest.TestCase):
    def test_generation_defaults_are_disabled_and_use_leonardo(self):
        config = default_video_generation_config()
        self.assertFalse(config.enabled)
        self.assertEqual(config.provider, "leonardo")
        self.assertEqual(config.model_id, "phoenix-v1.0")
        self.assertEqual(config.motion_model_id, "motion_2.0-fast")
        self.assertEqual(config.motion_mode, "RESOLUTION_480")
        self.assertEqual((config.motion_width, config.motion_height), (832, 480))
        self.assertEqual(config.ratio, "1280:720")
        self.assertEqual(config.clip_duration_seconds, 5)
        self.assertIsNone(config.api_key)

    def test_assembly_defaults_match_720p_24fps(self):
        config = default_video_assembly_config()
        self.assertEqual((config.width, config.height, config.fps), (1280, 720, 24))
        self.assertEqual(config.video_codec, "libx264")
        self.assertEqual(config.audio_codec, "aac")
        self.assertEqual(config.audio_sample_rate, 44100)

    def test_qa_defaults_match_assembly_target(self):
        config = default_video_qa_config()
        self.assertEqual(config.expected_width, 1280)
        self.assertEqual(config.expected_height, 720)
        self.assertEqual(config.expected_fps, 24.0)
        self.assertEqual(config.duration_tolerance_seconds, 0.35)


class VideoConfigEnvTests(unittest.TestCase):
    def test_runway_api_key_is_read_but_generation_stays_opt_in(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "runway",
            "RUNWAY_API_KEY": "test-key-not-real",
            "VIDEO_GENERATION_ENABLED": "false",
            "RUNWAY_MODEL_ID": "gen4.5",
            "RUNWAY_RATIO": "1280:720",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            config = load_video_generation_config()
        self.assertEqual(config.api_key, "test-key-not-real")
        self.assertFalse(config.enabled)

    def test_runwayml_api_secret_alias_is_accepted(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "runway",
            "RUNWAYML_API_SECRET": "alias-key",
            "RUNWAY_API_KEY": "",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("RUNWAY_API_KEY", None)
            config = load_video_generation_config()
        self.assertEqual(config.api_key, "alias-key")

    def test_enabled_flag_must_be_boolean(self):
        with mock.patch.dict(os.environ, {"VIDEO_GENERATION_ENABLED": "sometimes"}, clear=False):
            with self.assertRaises(ValueError):
                load_video_generation_config()

    def test_default_provider_is_leonardo_without_env_override(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "",
            "VIDEO_GENERATION_ENABLED": "false",
            "LEONARDO_API_KEY": "leo-default-key",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            os.environ.pop("VIDEO_GENERATION_PROVIDER", None)
            config = load_video_generation_config()
        self.assertEqual(config.provider, "leonardo")
        self.assertEqual(config.api_key, "leo-default-key")
        self.assertFalse(config.enabled)
        self.assertEqual(config.motion_model_id, "motion_2.0-fast")

    def test_leonardo_provider_reads_leonardo_key_and_stays_opt_in(self):
        env = {
            "VIDEO_GENERATION_PROVIDER": "leonardo",
            "LEONARDO_API_KEY": "leo-test-key",
            "VIDEO_GENERATION_ENABLED": "false",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            config = load_video_generation_config()
        self.assertEqual(config.provider, "leonardo")
        self.assertEqual(config.api_key, "leo-test-key")
        self.assertFalse(config.enabled)
        self.assertEqual(config.model_id, "phoenix-v1.0")

    def test_assembly_and_qa_follow_resolution_env(self):
        env = {
            "VIDEO_WIDTH": "1920",
            "VIDEO_HEIGHT": "1080",
            "VIDEO_FPS": "30",
            "RUNWAY_RATIO": "1920:1080",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            assembly = load_video_assembly_config()
            qa = load_video_qa_config()
        self.assertEqual((assembly.width, assembly.height, assembly.fps), (1920, 1080, 30))
        self.assertEqual((qa.expected_width, qa.expected_height), (1920, 1080))
        self.assertEqual(qa.expected_fps, 30.0)


if __name__ == "__main__":
    unittest.main()
