"""Authorize the local YouTube publisher. Read-only; does not upload."""

from __future__ import annotations

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.publishing.youtube import (
    YouTubePublishingService,
    format_channel_verification,
    get_youtube_credentials,
    verify_authenticated_channel,
)
from services.publishing.youtube.oauth import assert_no_secret_leak, resolve_oauth_path


if __name__ == "__main__":
    print("YouTube OAuth agent started...")
    print("Mode: authorize + read-only channels.list. No video upload.")
    service = YouTubePublishingService()
    print(f"YOUTUBE_PUBLISH_ENABLED={service.config.enabled}")
    token_path = resolve_oauth_path(service.config.token_file)
    authorization_needed = not token_path.is_file()
    credentials = get_youtube_credentials(service.config, interactive=True)
    channel = verify_authenticated_channel(service.config, interactive=False)
    report = format_channel_verification(
        channel,
        token_path=token_path,
        publishing_enabled=service.config.enabled,
        authorization_completed=True,
    )
    assert_no_secret_leak(report, credentials)
    print(report)
    if authorization_needed:
        print("Browser authorization stored a local refresh token.")
    print("Read-only verification complete. No videos.insert or thumbnail upload.")
