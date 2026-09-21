"""Desktop OAuth 2.0 helpers for YouTube Data API v3.

Secrets are read from local files and are never printed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from config.settings import PROJECT_ROOT, YouTubePublishConfig, load_youtube_publish_config
from services.publishing.youtube.errors import YouTubeCredentialsError, YouTubePublishError


YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube"
CHANNEL_LIST_PARTS = "snippet,contentDetails,statistics"

FlowRunner = Callable[[InstalledAppFlow], Credentials]


def resolve_oauth_path(path: Path | str) -> Path:
    candidate = Path(path)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def parse_scopes(scopes: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
    if isinstance(scopes, str):
        return tuple(part for part in scopes.split() if part)
    return tuple(scopes)


def require_client_secrets_file(config: YouTubePublishConfig) -> Path:
    path = resolve_oauth_path(config.client_secrets_file)
    if path.is_file():
        return path
    if config.client_id and config.client_secret:
        raise YouTubeCredentialsError(
            "YouTube OAuth client JSON is missing; env client id/secret can "
            "refresh a stored token but cannot start the browser flow."
        )
    raise YouTubeCredentialsError(
        f"Missing YouTube OAuth client JSON: {path.as_posix()}."
    )


def require_token_file(config: YouTubePublishConfig, *, must_exist: bool = True) -> Path:
    path = resolve_oauth_path(config.token_file)
    if must_exist and not path.is_file() and not config.refresh_token:
        raise YouTubeCredentialsError(
            f"Missing YouTube OAuth token: {path.as_posix()}. "
            "Run the YouTube OAuth agent to authorize this machine."
        )
    return path


def load_stored_credentials(
    config: YouTubePublishConfig,
) -> Credentials | None:
    scopes = list(config.scope_list())
    token_path = resolve_oauth_path(config.token_file)
    if token_path.is_file():
        return Credentials.from_authorized_user_file(str(token_path), scopes)
    if config.client_id and config.client_secret and config.refresh_token:
        return Credentials(
            token=None,
            refresh_token=config.refresh_token,
            token_uri=config.token_uri,
            client_id=config.client_id,
            client_secret=config.client_secret,
            scopes=scopes,
        )
    return None


def save_credentials(credentials: Credentials, token_path: Path) -> Path:
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    try:
        os.chmod(token_path, 0o600)
    except OSError:
        pass
    return token_path


def _run_installed_app_flow(flow: InstalledAppFlow) -> Credentials:
    return flow.run_local_server(
        host="localhost",
        port=0,
        prompt="consent",
        access_type="offline",
        open_browser=True,
        authorization_prompt_message=(
            "Open the Google authorization page in your browser and approve "
            "Rahasya Ke Peeche Publisher. Use the Google account that owns "
            "the Rahasya Ke Peeche YouTube channel."
        ),
        success_message=(
            "Authorization complete. You may close this tab. "
            "This app will only run a read-only channel check next."
        ),
    )


def get_youtube_credentials(
    config: YouTubePublishConfig | None = None,
    *,
    interactive: bool = False,
    request: Request | None = None,
    run_flow: FlowRunner | None = None,
) -> Credentials:
    """Load or refresh credentials. Browser consent runs only when needed."""
    resolved = config or load_youtube_publish_config()
    scopes = list(resolved.scope_list())
    credentials = load_stored_credentials(resolved)
    token_path = resolve_oauth_path(resolved.token_file)

    if credentials and credentials.valid:
        return credentials

    if credentials and credentials.expired and credentials.refresh_token:
        try:
            credentials.refresh(request or Request())
        except Exception as exc:
            if not interactive:
                raise YouTubeCredentialsError(
                    "YouTube OAuth token refresh failed. Re-run the OAuth agent."
                ) from exc
            credentials = None
        else:
            save_credentials(credentials, token_path)
            return credentials

    if not interactive:
        if not resolved.has_client_secrets():
            path = resolve_oauth_path(resolved.client_secrets_file)
            raise YouTubeCredentialsError(
                f"Missing YouTube OAuth client JSON: {path.as_posix()}."
            )
        require_token_file(resolved, must_exist=True)
        raise YouTubeCredentialsError(
            f"YouTube OAuth token is missing or invalid: {token_path.as_posix()}."
        )

    secrets_path = require_client_secrets_file(resolved)
    flow = InstalledAppFlow.from_client_secrets_file(str(secrets_path), scopes)
    runner = run_flow or _run_installed_app_flow
    credentials = runner(flow)
    if not credentials.refresh_token:
        raise YouTubeCredentialsError(
            "OAuth completed without a refresh token. Re-authorize with consent."
        )
    save_credentials(credentials, token_path)
    return credentials


def build_youtube_client(
    config: YouTubePublishConfig | None = None,
    *,
    interactive: bool = False,
    credentials: Credentials | None = None,
    discovery_build: Callable[..., Any] | None = None,
) -> Any:
    resolved = config or load_youtube_publish_config()
    creds = credentials or get_youtube_credentials(resolved, interactive=interactive)
    builder = discovery_build or build
    return builder("youtube", "v3", credentials=creds, cache_discovery=False)


@dataclass(frozen=True)
class AuthenticatedChannel:
    channel_id: str
    title: str
    custom_url: str | None
    hidden_subscriber_count: bool | None


def verify_authenticated_channel(
    config: YouTubePublishConfig | None = None,
    *,
    interactive: bool = False,
    youtube_client: Any | None = None,
) -> AuthenticatedChannel:
    """Read-only channels.list(mine=true). Never uploads."""
    resolved = config or load_youtube_publish_config()
    client = youtube_client or build_youtube_client(resolved, interactive=interactive)
    response = (
        client.channels()
        .list(part=CHANNEL_LIST_PARTS, mine=True)
        .execute()
    )
    items = response.get("items") if isinstance(response, dict) else None
    if not items:
        raise YouTubePublishError(
            "Authenticated Google account has no accessible YouTube channel."
        )
    item = items[0]
    snippet = item.get("snippet") or {}
    statistics = item.get("statistics") or {}
    channel_id = str(item.get("id") or "").strip()
    title = str(snippet.get("title") or "").strip()
    if not channel_id or not title:
        raise YouTubePublishError("channels.list did not return a channel id and title.")
    custom_url = snippet.get("customUrl")
    hidden = statistics.get("hiddenSubscriberCount")
    return AuthenticatedChannel(
        channel_id=channel_id,
        title=title,
        custom_url=str(custom_url) if custom_url else None,
        hidden_subscriber_count=bool(hidden) if hidden is not None else None,
    )


def format_channel_verification(
    channel: AuthenticatedChannel,
    *,
    token_path: Path,
    publishing_enabled: bool,
    authorization_completed: bool,
) -> str:
    lines = [
        "YouTube OAuth verification",
        f"publishing_enabled={publishing_enabled}",
        f"authorization_completed={authorization_completed}",
        f"channel_title={channel.title}",
        f"channel_id={channel.channel_id}",
        f"token_file={resolve_oauth_path(token_path).as_posix()}",
        "secrets_logged=false",
        "upload_called=false",
    ]
    if channel.custom_url:
        lines.append(f"channel_custom_url={channel.custom_url}")
    return "\n".join(lines)


def assert_no_secret_leak(payload: str, credentials: Credentials | None = None) -> None:
    haystack = payload
    if credentials is not None:
        if credentials.token and credentials.token in haystack:
            raise YouTubePublishError("Access token leaked into output.")
        if credentials.refresh_token and credentials.refresh_token in haystack:
            raise YouTubePublishError("Refresh token leaked into output.")
        if credentials.client_secret and credentials.client_secret in haystack:
            raise YouTubePublishError("Client secret leaked into output.")
    if "client_secret" in haystack.lower() and "client_secrets_file" not in haystack.lower():
        raise YouTubePublishError("Client secret leaked into output.")
