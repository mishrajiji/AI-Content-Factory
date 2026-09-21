"""YouTube Data API v3 publishing adapter.

Uploads are blocked unless YOUTUBE_PUBLISH_ENABLED=true. Dry-run never
opens a network connection.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any, Callable
from urllib import error, request

from googleapiclient.http import MediaFileUpload

from config.settings import YouTubePublishConfig, load_youtube_publish_config
from services.publishing.youtube.errors import (
    YouTubeCredentialsError,
    YouTubePublishDisabledError,
    YouTubePublishError,
    YouTubePublishValidationError,
)
from services.publishing.youtube.manifest import write_youtube_manifest
from services.publishing.youtube.metadata import parse_publish_package, resolve_project_path
from services.publishing.youtube.models import (
    DryRunResult,
    FileCheck,
    ParsedPublishPackage,
    ShortMediaInfo,
    YouTubePublishRequest,
)
from services.publishing.youtube.oauth import (
    AuthenticatedChannel,
    build_youtube_client,
    get_youtube_credentials,
    resolve_oauth_path,
    verify_authenticated_channel,
)


class YouTubePublishingService:
    """Prepare and (later) send YouTube uploads. Network is gated."""

    name = "youtube"

    def __init__(self, config: YouTubePublishConfig | None = None) -> None:
        self.config = config or load_youtube_publish_config()
        self.config.validate()

    def is_configured(self) -> bool:
        return self.config.is_configured()

    def require_credentials(self) -> None:
        missing: list[str] = []
        if not self.config.has_client_secrets():
            path = resolve_oauth_path(self.config.client_secrets_file)
            missing.append(f"OAuth client JSON ({path.as_posix()})")
        if not self.config.has_oauth_token():
            path = resolve_oauth_path(self.config.token_file)
            missing.append(f"OAuth token ({path.as_posix()})")
        if missing:
            joined = "; ".join(missing)
            raise YouTubeCredentialsError(
                f"Missing YouTube OAuth credentials: {joined}."
            )

    def require_publishing_enabled(self) -> None:
        if not self.config.enabled:
            raise YouTubePublishDisabledError(
                "YouTube publishing is disabled. Set YOUTUBE_PUBLISH_ENABLED=true "
                "only when a real upload is approved."
            )

    def _guard_publish(self) -> None:
        self.require_publishing_enabled()
        self.require_credentials()

    def get_credentials(self, *, interactive: bool = False):
        return get_youtube_credentials(self.config, interactive=interactive)

    def build_api_client(self, *, interactive: bool = False):
        return build_youtube_client(self.config, interactive=interactive)

    def verify_authenticated_channel(
        self, *, interactive: bool = False
    ) -> AuthenticatedChannel:
        """Read-only account check. Does not require publishing to be enabled."""
        return verify_authenticated_channel(self.config, interactive=interactive)

    def require_expected_channel(
        self,
        expected_title: str = "Rahasya Ke Peeche",
        *,
        interactive: bool = False,
    ) -> AuthenticatedChannel:
        channel = self.verify_authenticated_channel(interactive=interactive)
        if channel.title != expected_title:
            raise YouTubePublishValidationError(
                f"Authenticated channel is {channel.title!r}, expected {expected_title!r}."
            )
        return channel

    def build_oauth_token_request(self) -> dict[str, str]:
        """Construct the OAuth refresh payload. Does not send it."""
        self.require_credentials()
        return {
            "client_id": self.config.client_id or "",
            "client_secret": self.config.client_secret or "",
            "refresh_token": self.config.refresh_token or "",
            "grant_type": "refresh_token",
        }

    def build_publish_requests(
        self, package: ParsedPublishPackage | None = None
    ) -> tuple[YouTubePublishRequest, ...]:
        parsed = package or parse_publish_package(config=self.config)
        longform = YouTubePublishRequest(
            kind="longform",
            endpoint=f"{self.config.upload_base_url}/videos",
            http_method="POST",
            video_path=parsed.video_path,
            thumbnail_path=parsed.thumbnail_path,
            title=parsed.title,
            description=parsed.description,
            tags=parsed.tags,
            hashtags=parsed.hashtags,
            privacy_status=parsed.privacy_status,
            category_id=self.config.category_id,
            default_language=self.config.default_language,
        )
        shorts = []
        for item in parsed.shorts:
            shorts.append(
                YouTubePublishRequest(
                    kind="short",
                    endpoint=f"{self.config.upload_base_url}/videos",
                    http_method="POST",
                    video_path=item.video_path,
                    thumbnail_path=None,
                    title=item.title,
                    description=_short_description(item.caption, item.hashtags),
                    tags=tuple(
                        tag.lstrip("#") for tag in item.hashtags if tag.lstrip("#")
                    ),
                    hashtags=item.hashtags,
                    privacy_status=parsed.privacy_status,
                    category_id=self.config.category_id,
                    default_language=self.config.default_language,
                )
            )
        thumbnail = YouTubePublishRequest(
            kind="thumbnail",
            endpoint=f"{self.config.api_base_url}/youtube/v3/thumbnails/set",
            http_method="POST",
            video_path=parsed.video_path,
            thumbnail_path=parsed.thumbnail_path,
            title=parsed.title,
            description=parsed.description,
            tags=parsed.tags,
            hashtags=parsed.hashtags,
            privacy_status=parsed.privacy_status,
            category_id=self.config.category_id,
            default_language=self.config.default_language,
        )
        return (longform, *shorts, thumbnail)

    def validate_files(
        self, package: ParsedPublishPackage | None = None
    ) -> list[FileCheck]:
        parsed = package
        metadata_path = resolve_project_path(self.config.metadata_file)
        video_path = resolve_project_path(self.config.video_file)
        thumbnail_path = resolve_project_path(self.config.thumbnail_file)
        short_paths = [resolve_project_path(path) for path in self.config.short_files]
        if parsed is not None:
            metadata_path = parsed.metadata_path
            video_path = parsed.video_path
            thumbnail_path = parsed.thumbnail_path
            short_paths = [item.video_path for item in parsed.shorts]

        checks = [
            _check_file("longform_video", video_path),
            _check_file("thumbnail", thumbnail_path),
            _check_file("metadata", metadata_path),
        ]
        for index, path in enumerate(short_paths, start=1):
            checks.append(_check_file(f"short_{index:02d}", path))
        return checks

    def dry_run(
        self,
        *,
        write_manifest: bool = False,
        manifest_path: Path | str | None = None,
    ) -> DryRunResult:
        errors: list[str] = []
        package: ParsedPublishPackage | None = None
        requests: tuple[YouTubePublishRequest, ...] = ()
        try:
            package = parse_publish_package(config=self.config)
        except YouTubePublishValidationError as exc:
            errors.append(str(exc))

        checks = self.validate_files(package)
        for check in checks:
            if not check.ok:
                errors.append(f"{check.role}: {check.detail}")

        if package is not None:
            try:
                requests = self.build_publish_requests(package)
                for item in requests:
                    body = item.api_body()
                    if "client_secret" in json.dumps(body):
                        errors.append("Publish request unexpectedly contains a secret.")
            except YouTubePublishError as exc:
                errors.append(str(exc))
            if write_manifest:
                destination = manifest_path or self.config.manifest_file
                write_youtube_manifest(package, destination)

        return DryRunResult(
            ok=not errors,
            checks=checks,
            errors=errors,
            package=package,
            publish_requests=requests,
            network_called=False,
        )

    def publish(self, package: ParsedPublishPackage | None = None) -> None:
        """Real upload entrypoint. Blocked when publishing is disabled."""
        self._guard_publish()
        parsed = package or parse_publish_package(config=self.config)
        checks = self.validate_files(parsed)
        failed = [check for check in checks if not check.ok]
        if failed:
            details = "; ".join(f"{item.role}: {item.detail}" for item in failed)
            raise YouTubePublishValidationError(details)
        requests = self.build_publish_requests(parsed)
        for item in requests:
            self._send_publish_request(item)

    def inspect_short_media(self, path: Path | str) -> ShortMediaInfo:
        resolved = resolve_project_path(path)
        check = _check_file("short", resolved)
        if not check.ok:
            raise YouTubePublishValidationError(f"{resolved.as_posix()}: {check.detail}")
        probe = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                resolved.as_posix(),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if probe.returncode != 0:
            detail = (probe.stderr or probe.stdout or "ffprobe failed").strip()
            raise YouTubePublishValidationError(
                f"Could not inspect Short media {resolved.as_posix()}: {detail}"
            )
        try:
            payload = json.loads(probe.stdout)
            stream = (payload.get("streams") or [{}])[0]
            width = int(stream.get("width") or 0)
            height = int(stream.get("height") or 0)
            duration = float((payload.get("format") or {}).get("duration") or 0)
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            raise YouTubePublishValidationError(
                f"Could not parse Short media probe for {resolved.as_posix()}."
            ) from exc
        info = ShortMediaInfo(
            path=resolved,
            width=width,
            height=height,
            duration_seconds=duration,
        )
        if not info.is_vertical_9_16:
            raise YouTubePublishValidationError(
                f"{resolved.as_posix()} is {width}x{height}, expected vertical 9:16."
            )
        if not info.under_three_minutes:
            raise YouTubePublishValidationError(
                f"{resolved.as_posix()} duration {duration:.2f}s is not under 3 minutes."
            )
        return info

    def upload_short(
        self,
        publish_request: YouTubePublishRequest,
        *,
        youtube_client: Any | None = None,
        media_upload_factory: Callable[..., Any] | None = None,
    ) -> dict[str, Any]:
        """Upload one Short via videos.insert. Never uploads long-form or thumbnails."""
        if publish_request.kind != "short":
            raise YouTubePublishValidationError(
                f"upload_short refused kind={publish_request.kind!r}."
            )
        if publish_request.privacy_status != "private":
            raise YouTubePublishValidationError(
                "Shorts must be uploaded with privacyStatus=private."
            )
        self._guard_publish()
        video_path = resolve_project_path(publish_request.video_path)
        check = _check_file("short", video_path)
        if not check.ok:
            raise YouTubePublishValidationError(f"{video_path.as_posix()}: {check.detail}")
        self.inspect_short_media(video_path)

        factory = media_upload_factory or MediaFileUpload
        media = factory(
            video_path.as_posix(),
            mimetype="video/mp4",
            resumable=True,
        )
        client = youtube_client or self.build_api_client(interactive=False)
        body = publish_request.api_body()
        body["status"]["privacyStatus"] = "private"
        insert = client.videos().insert(
            part="snippet,status",
            body=body,
            media_body=media,
        )
        response = insert.execute(num_retries=0)
        if not isinstance(response, dict) or not str(response.get("id") or "").strip():
            raise YouTubePublishError("videos.insert did not return a YouTube video id.")
        return response

    def verify_uploaded_video(
        self,
        video_id: str,
        *,
        expected_title: str,
        expected_privacy: str = "private",
        youtube_client: Any | None = None,
    ) -> dict[str, Any]:
        """Read-only videos.list check. Does not require publishing to be enabled."""
        video_id = str(video_id or "").strip()
        if not video_id:
            raise YouTubePublishValidationError("YouTube video id is missing.")
        client = youtube_client or self.build_api_client(interactive=False)
        response = (
            client.videos()
            .list(part="status,snippet", id=video_id)
            .execute(num_retries=0)
        )
        items = response.get("items") if isinstance(response, dict) else None
        if not items:
            raise YouTubePublishError(f"videos.list returned no item for {video_id}.")
        item = items[0]
        status = item.get("status") or {}
        snippet = item.get("snippet") or {}
        privacy = str(status.get("privacyStatus") or "").strip()
        title = str(snippet.get("title") or "").strip()
        if privacy != expected_privacy:
            raise YouTubePublishError(
                f"Video {video_id} privacyStatus={privacy!r}, expected {expected_privacy!r}."
            )
        if title != expected_title:
            raise YouTubePublishError(
                f"Video {video_id} title={title!r}, expected {expected_title!r}."
            )
        return item

    def _send_publish_request(self, publish_request: YouTubePublishRequest) -> dict[str, Any]:
        self._guard_publish()
        token = self._refresh_access_token()
        if publish_request.kind == "thumbnail":
            if publish_request.thumbnail_path is None:
                raise YouTubePublishValidationError("Thumbnail path is missing.")
            return self._http(
                "POST",
                f"{publish_request.endpoint}?videoId=PENDING",
                headers={"Authorization": f"Bearer {token}"},
                data=b"",
            )
        query = "uploadType=resumable&part=snippet,status"
        return self._http(
            publish_request.http_method,
            f"{publish_request.endpoint}?{query}",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json; charset=UTF-8",
                "X-Upload-Content-Type": "video/*",
            },
            data=json.dumps(publish_request.api_body()).encode("utf-8"),
        )

    def _refresh_access_token(self) -> str:
        self._guard_publish()
        credentials = get_youtube_credentials(self.config, interactive=False)
        token = credentials.token
        if not token:
            raise YouTubePublishError("OAuth credentials did not include an access token.")
        return str(token)

    def _http(
        self,
        method: str,
        url: str,
        headers: dict[str, str] | None = None,
        data: bytes | None = None,
    ) -> dict[str, Any]:
        self.require_publishing_enabled()
        req = request.Request(url, data=data, method=method, headers=headers or {})
        try:
            with request.urlopen(req, timeout=60) as response:
                raw = response.read().decode("utf-8")
        except error.URLError as exc:
            raise YouTubePublishError(f"YouTube HTTP request failed: {exc}") from exc
        if not raw:
            return {}
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise YouTubePublishError("YouTube HTTP response was not JSON.") from exc
        if not isinstance(parsed, dict):
            raise YouTubePublishError("YouTube HTTP response was not an object.")
        return parsed


def _check_file(role: str, path: Path) -> FileCheck:
    resolved = resolve_project_path(path)
    exists = resolved.is_file()
    readable = exists and os.access(resolved, os.R_OK)
    non_empty = exists and resolved.stat().st_size > 0
    ok = exists and readable and non_empty
    if not exists:
        detail = "file does not exist"
    elif not readable:
        detail = "file is not readable"
    elif not non_empty:
        detail = "file is empty"
    else:
        detail = "ok"
    return FileCheck(
        role=role,
        path=resolved.as_posix(),
        exists=exists,
        readable=readable,
        non_empty=non_empty,
        ok=ok,
        detail=detail,
    )


def _short_description(caption: str, hashtags: tuple[str, ...]) -> str:
    tags = " ".join(hashtags)
    if tags and tags not in caption:
        return f"{caption.rstrip()}\n\n{tags}".strip()
    return caption.strip()
