"""Dry-run YouTube publishing for V1. Does not upload and does not call AI APIs."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.publishing.youtube import YouTubePublishingService, write_youtube_manifest


if __name__ == "__main__":
    print("YouTube publish agent started...")
    print("Mode: dry-run. No YouTube upload. No Leonardo/Runway/OpenAI/ElevenLabs.")
    service = YouTubePublishingService()
    print(f"YOUTUBE_PUBLISH_ENABLED={service.config.enabled}")
    result = service.dry_run(write_manifest=True)
    if result.package is not None:
        manifest = write_youtube_manifest(result.package, service.config.manifest_file)
        print(f"Manifest written: {manifest}")
    print(f"Dry-run ok={result.ok} network_called={result.network_called}")
    for check in result.checks:
        print(f"  [{check.role}] {check.detail}: {check.path}")
    if result.errors:
        print("Errors:")
        for item in result.errors:
            print(f"  - {item}")
        raise SystemExit(1)
    print("Dry-run passed. Publishing status remains NOT_PUBLISHED.")
