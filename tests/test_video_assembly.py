import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import default_video_assembly_config
from services.production_plan import load_production_plan
from services.scene_plan import plan_scenes_locally
from services.video_assembly import (
    VideoAssemblyError,
    VisualAsset,
    assemble_video,
    build_normalize_command,
    build_production_visual_timeline,
    classify_media,
    prepare_assembly_plan,
    prepare_production_assembly_plan,
)


V3_SCRIPT = ROOT / "content/scripts/miracles_supernatural_script_hi_v3.md"


def _tiny_plan(audio_duration: float = 30.0):
    script = "Hook line here.\n\nLonger explanation paragraph with several extra words.\n\nClosing thought."
    return plan_scenes_locally(
        script,
        source_script="script.md",
        source_audio="voice.mp3",
        audio_duration_seconds=audio_duration,
    )


class VideoAssemblyLogicTests(unittest.TestCase):
    def test_images_and_videos_are_classified(self):
        self.assertEqual(classify_media(Path("scene.png")), "image")
        self.assertEqual(classify_media(Path("scene.mp4")), "video")
        with self.assertRaises(VideoAssemblyError):
            classify_media(Path("scene.txt"))

    def test_missing_assets_block_assembly_without_writing_output(self):
        plan = _tiny_plan()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "out.mp4"
            with self.assertRaises(VideoAssemblyError) as ctx:
                assemble_video(
                    plan,
                    audio_path=root / "missing.mp3",
                    output_path=output,
                    assets_dir=root / "assets",
                    work_dir=root / "work",
                )
            self.assertFalse(output.exists())
            self.assertIn("not ready", str(ctx.exception).lower())

    def test_image_clip_command_holds_still_for_scene_duration(self):
        asset = VisualAsset(
            scene_number=1,
            path=Path("scene_01.png"),
            start_seconds=0,
            end_seconds=12.5,
            duration_seconds=12.5,
            media_kind="image",
        )
        command = build_normalize_command(
            asset,
            Path("clip.mp4"),
            default_video_assembly_config(),
            "ffmpeg",
        )
        self.assertIn("-loop", command)
        self.assertIn("12.500", command)
        self.assertIn("scale=1280:720", " ".join(command))
        self.assertIn("-an", command)

    def test_prepared_plan_is_ready_when_every_scene_has_an_asset(self):
        plan = _tiny_plan()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            audio = root / "voice.mp3"
            audio.write_bytes(b"ID3")
            mapping = {}
            for scene in plan.scenes:
                path = assets / f"scene_{scene.scene_number:02d}.jpg"
                path.write_bytes(b"fake-image")
                mapping[scene.scene_number] = path
            prepared = prepare_assembly_plan(
                plan,
                audio_path=audio,
                output_path=root / "miracles_supernatural_v1.mp4",
                assets_dir=assets,
                work_dir=root / "work",
                mapping=mapping,
            )
            self.assertTrue(prepared.ready)
            self.assertEqual(len(prepared.assets), len(plan.scenes))
            concat_step = [item for item in prepared.commands if item and item[0] == "WRITE_CONCAT"]
            self.assertEqual(len(concat_step), 1)
            mux = prepared.commands[-1]
            self.assertIn("-c:v", mux)
            self.assertIn("copy", mux)
            self.assertIn(str(audio), mux)
            self.assertAlmostEqual(sum(item.duration_seconds for item in prepared.assets), 30.0, places=1)

    def test_timeline_durations_match_scene_plan(self):
        script = V3_SCRIPT.read_text(encoding="utf-8")
        plan = plan_scenes_locally(
            script,
            source_script=str(V3_SCRIPT),
            source_audio="a.mp3",
            audio_duration_seconds=519.60,
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = root / "assets"
            assets.mkdir()
            mapping = {}
            for scene in plan.scenes:
                path = assets / f"scene_{scene.scene_number:02d}.mp4"
                path.write_bytes(b"fake")
                mapping[scene.scene_number] = path
            prepared = prepare_assembly_plan(
                plan,
                audio_path=root / "a.mp3",
                output_path=root / "out.mp4",
                assets_dir=assets,
                work_dir=root / "work",
                mapping=mapping,
            )
            for asset, scene in zip(prepared.assets, plan.scenes):
                self.assertEqual(asset.duration_seconds, scene.duration_seconds)
                self.assertEqual(asset.start_seconds, scene.start_seconds)

    def test_still_with_camera_movement_uses_ken_burns_filter(self):
        asset = VisualAsset(
            scene_number=1,
            path=Path("img_hospital_corridor.jpg"),
            start_seconds=0,
            end_seconds=12.0,
            duration_seconds=12.0,
            media_kind="image",
            camera_movement="slow_push_in",
        )
        command = build_normalize_command(
            asset,
            Path("clip.mp4"),
            default_video_assembly_config(),
            "ffmpeg",
        )
        self.assertIn("zoompan", " ".join(command))

    def test_short_video_is_looped_to_cover_scene_duration(self):
        asset = VisualAsset(
            scene_number=3,
            path=Path("vid_agency_night.mp4"),
            start_seconds=0,
            end_seconds=24.9,
            duration_seconds=24.9,
            media_kind="video",
        )
        command = build_normalize_command(
            asset,
            Path("clip.mp4"),
            default_video_assembly_config(),
            "ffmpeg",
        )
        self.assertIn("-stream_loop", command)
        self.assertIn("24.900", command)

    def test_production_plan_timeline_covers_narration_without_gaps(self):
        production = load_production_plan(
            ROOT / "content/output/video/miracles_supernatural_production_plan.json"
        )
        assets_dir = ROOT / "content/output/video/assets"
        assets, missing = build_production_visual_timeline(production, assets_dir)
        self.assertEqual(missing, [])
        self.assertTrue(assets)
        self.assertLessEqual(assets[0].start_seconds, 0.08)
        self.assertAlmostEqual(
            assets[-1].end_seconds,
            production.audio_duration_seconds,
            places=1,
        )
        motion_ids = {item.asset_id for item in assets if item.media_kind == "video"}
        self.assertIn("vid_hook_ambiguous_light", motion_ids)
        self.assertIn("vid_agency_night", motion_ids)
        image_ids = {item.asset_id for item in assets if item.media_kind == "image"}
        self.assertIn("img_hospital_corridor", image_ids)
        self.assertIn("img_lourdes_pilgrims", image_ids)
        graphic_ids = {item.asset_id for item in assets}
        self.assertIn("mg_three_questions", graphic_ids)
        self.assertTrue(any(item.overlay_text for item in assets))

    def test_production_plan_is_ready_with_existing_assets(self):
        production = load_production_plan(
            ROOT / "content/output/video/miracles_supernatural_production_plan.json"
        )
        audio = ROOT / "content/output/audio/miracles_supernatural_hi_v3.mp3"
        self.assertTrue(audio.exists())
        with tempfile.TemporaryDirectory() as tmp:
            prepared = prepare_production_assembly_plan(
                production,
                audio_path=audio,
                output_path=Path(tmp) / "miracles_supernatural_v1.mp4",
                assets_dir=ROOT / "content/output/video/assets",
                work_dir=Path(tmp) / "work",
            )
        self.assertTrue(prepared.ready)
        self.assertGreater(len(prepared.assets), 14)


if __name__ == "__main__":
    unittest.main()
