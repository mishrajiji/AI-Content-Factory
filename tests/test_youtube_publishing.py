import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.settings import (
    YouTubePublishConfig,
    default_youtube_publish_config,
    load_youtube_publish_config,
)
from services.publishing.youtube import (
    YouTubeCredentialsError,
    YouTubePublishDisabledError,
    YouTubePublishValidationError,
    YouTubePublishingService,
    parse_publish_package,
)
from services.publishing.youtube.metadata import parse_publish_package_text
from services.publishing.youtube.oauth import (
    AuthenticatedChannel,
    assert_no_secret_leak,
    build_youtube_client,
    format_channel_verification,
    get_youtube_credentials,
    verify_authenticated_channel,
)


SAMPLE_PACKAGE = """# YouTube publish package

## YouTube title (final)

**क्या हर अनोखी घटना चमत्कार होती है?**

## YouTube description (final)

```
Hook line one.

#चमत्कार #अलौकिक
```

## YouTube hashtags (final)

Public set (use in description):

`#चमत्कार` `#अलौकिक` `#हिंदीडॉक्यूमेंट्री`

## Shorts / Reels (3 existing cuts)

### Short 1 — Opening question

| Field | Value |
|---|---|
| **Title / hook** | क्या हर अनोखी घटना चमत्कार होती है? |
| **Start** | `0:00` |
| **End** | `0:43` |
| **Duration** | ~43s |

**Caption:**

Hook caption for short one.

**Hashtags:** `#चमत्कार` `#shorts`

### Short 2 — Fatima, competing readings

| Field | Value |
|---|---|
| **Title / hook** | बहुत लोगों ने देखा—वर्णन एक जैसे नहीं थे |
| **Start** | `6:48` |
| **End** | `7:12` |
| **Duration** | ~24s |

**Caption:**

Fatima caption.

**Hashtags:** `#फातिमा` `#shorts`

### Short 3 — Open ending

| Field | Value |
|---|---|
| **Title / hook** | सवाल खुला है |
| **Start** | `8:04` |
| **End** | `8:40` |
| **Duration** | ~36s |

**Caption:**

Ending caption.

**Hashtags:** `#mystery` `#shorts`

## Factual guardrails
"""


def _write_bytes(path: Path, data: bytes = b"asset") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _config(tmp: Path, **overrides) -> YouTubePublishConfig:
    video = tmp / "video.mp4"
    thumb = tmp / "thumb.jpg"
    meta = tmp / "package.md"
    short1 = tmp / "shorts" / "s1.mp4"
    short2 = tmp / "shorts" / "s2.mp4"
    short3 = tmp / "shorts" / "s3.mp4"
    values = dict(
        enabled=False,
        client_id=None,
        client_secret=None,
        refresh_token=None,
        token_uri="https://oauth2.googleapis.com/token",
        api_base_url="https://www.googleapis.com",
        upload_base_url="https://www.googleapis.com/upload/youtube/v3",
        scopes="https://www.googleapis.com/auth/youtube.upload",
        privacy_status="private",
        category_id="27",
        default_language="hi",
        video_file=video,
        thumbnail_file=thumb,
        metadata_file=meta,
        shorts_dir=tmp / "shorts",
        short_files=(short1, short2, short3),
        manifest_file=tmp / "manifest.json",
        client_secrets_file=tmp / "youtube_client_secret.json",
        token_file=tmp / "youtube_token.json",
    )
    values.update(overrides)
    return YouTubePublishConfig(**values)


def _populated_tmp() -> tempfile.TemporaryDirectory:
    tmp = tempfile.TemporaryDirectory()
    root = Path(tmp.name)
    _write_bytes(root / "video.mp4")
    _write_bytes(root / "thumb.jpg")
    (root / "package.md").write_text(SAMPLE_PACKAGE, encoding="utf-8")
    _write_bytes(root / "shorts" / "s1.mp4")
    _write_bytes(root / "shorts" / "s2.mp4")
    _write_bytes(root / "shorts" / "s3.mp4")
    return tmp


class YouTubeConfigTests(unittest.TestCase):
    def test_defaults_are_disabled_and_private(self):
        config = default_youtube_publish_config()
        self.assertFalse(config.enabled)
        self.assertEqual(config.privacy_status, "private")
        self.assertIsNone(config.client_id)
        self.assertEqual(len(config.short_files), 3)

    def test_env_keeps_publishing_opt_in(self):
        env = {
            "YOUTUBE_PUBLISH_ENABLED": "false",
            "YOUTUBE_CLIENT_ID": "client",
            "YOUTUBE_CLIENT_SECRET": "secret",
            "YOUTUBE_REFRESH_TOKEN": "refresh",
        }
        with mock.patch.dict(os.environ, env, clear=False):
            config = load_youtube_publish_config()
        self.assertFalse(config.enabled)
        self.assertEqual(config.client_id, "client")


class YouTubeCredentialTests(unittest.TestCase):
    def test_missing_credentials_are_reported(self):
        with tempfile.TemporaryDirectory() as raw:
            service = YouTubePublishingService(_config(Path(raw), enabled=True))
            with self.assertRaisesRegex(YouTubeCredentialsError, "OAuth client JSON"):
                service.require_credentials()

    def test_is_configured_is_false_without_secrets(self):
        with tempfile.TemporaryDirectory() as raw:
            service = YouTubePublishingService(_config(Path(raw)))
            self.assertFalse(service.is_configured())

    def test_defaults_keep_upload_and_youtube_scopes(self):
        config = default_youtube_publish_config()
        self.assertIn("https://www.googleapis.com/auth/youtube.upload", config.scope_list())
        self.assertIn("https://www.googleapis.com/auth/youtube", config.scope_list())


class YouTubeDisabledPublishingTests(unittest.TestCase):
    def test_publish_is_blocked_when_disabled(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(
                _config(
                    Path(holder.name),
                    enabled=False,
                    client_id="id",
                    client_secret="secret",
                    refresh_token="refresh",
                )
            )
            service._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
            with self.assertRaises(YouTubePublishDisabledError):
                service.publish()
            service._http.assert_not_called()

    def test_http_helper_is_blocked_when_disabled(self):
        with tempfile.TemporaryDirectory() as raw:
            service = YouTubePublishingService(
                _config(
                    Path(raw),
                    enabled=False,
                    client_id="id",
                    client_secret="secret",
                    refresh_token="refresh",
                )
            )
            with self.assertRaises(YouTubePublishDisabledError):
                service._http("POST", "https://example.invalid")


class YouTubeMetadataParsingTests(unittest.TestCase):
    def test_sample_package_parses_title_description_hashtags_and_shorts(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            config = _config(tmp)
            parsed = parse_publish_package_text(
                SAMPLE_PACKAGE,
                video_path=config.video_file,
                thumbnail_path=config.thumbnail_file,
                metadata_path=config.metadata_file,
                short_files=config.short_files,
                privacy_status="private",
            )
        self.assertEqual(parsed.title, "क्या हर अनोखी घटना चमत्कार होती है?")
        self.assertIn("Hook line one.", parsed.description)
        self.assertIn("#हिंदीडॉक्यूमेंट्री", parsed.hashtags)
        self.assertEqual(parsed.tags[0], "चमत्कार")
        self.assertEqual(len(parsed.shorts), 3)
        self.assertEqual(parsed.shorts[1].title, "बहुत लोगों ने देखा—वर्णन एक जैसे नहीं थे")
        self.assertEqual(parsed.publishing_status, "NOT_PUBLISHED")

    def test_real_v1_package_parses(self):
        parsed = parse_publish_package()
        self.assertEqual(parsed.title, "क्या हर अनोखी घटना चमत्कार होती है?")
        self.assertIn("STEP ट्रायल", parsed.description)
        self.assertEqual(len(parsed.shorts), 3)
        self.assertTrue(all(item.caption for item in parsed.shorts))


class YouTubeFileValidationTests(unittest.TestCase):
    def test_missing_short_fails_validation(self):
        holder = _populated_tmp()
        with holder:
            tmp = Path(holder.name)
            (tmp / "shorts" / "s2.mp4").unlink()
            service = YouTubePublishingService(_config(tmp))
            checks = {item.role: item for item in service.validate_files()}
            self.assertTrue(checks["longform_video"].ok)
            self.assertFalse(checks["short_02"].ok)

    def test_empty_thumbnail_fails_validation(self):
        holder = _populated_tmp()
        with holder:
            tmp = Path(holder.name)
            (tmp / "thumb.jpg").write_bytes(b"")
            service = YouTubePublishingService(_config(tmp))
            checks = {item.role: item for item in service.validate_files()}
            self.assertFalse(checks["thumbnail"].ok)


class YouTubeDryRunTests(unittest.TestCase):
    def test_dry_run_passes_without_network_or_credentials(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(_config(Path(holder.name)))
            service._http = mock.Mock(side_effect=AssertionError("HTTP should not run"))
            result = service.dry_run(write_manifest=True)
            self.assertTrue(result.ok)
            self.assertFalse(result.network_called)
            service._http.assert_not_called()
            manifest = json.loads(service.config.manifest_file.read_text(encoding="utf-8"))
            self.assertEqual(manifest["publishing_status"], "NOT_PUBLISHED")
            self.assertEqual(len(manifest["shorts_paths"]), 3)
            self.assertIsNone(manifest["longform"]["youtube_video_id"])

    def test_dry_run_reports_unreadable_metadata(self):
        with tempfile.TemporaryDirectory() as raw:
            service = YouTubePublishingService(_config(Path(raw)))
            result = service.dry_run()
            self.assertFalse(result.ok)
            self.assertTrue(any("metadata" in item for item in result.errors))


class YouTubePublishRequestTests(unittest.TestCase):
    def test_requests_include_title_tags_privacy_and_omit_secrets(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(
                _config(
                    Path(holder.name),
                    client_id="id",
                    client_secret="super-secret-value",
                    refresh_token="refresh",
                )
            )
            requests = service.build_publish_requests()
            kinds = [item.kind for item in requests]
            self.assertEqual(kinds, ["longform", "short", "short", "short", "thumbnail"])
            longform = requests[0]
            body = longform.api_body()
            self.assertEqual(body["snippet"]["title"], "क्या हर अनोखी घटना चमत्कार होती है?")
            self.assertEqual(body["status"]["privacyStatus"], "private")
            self.assertIn("चमत्कार", body["snippet"]["tags"])
            serialized = json.dumps(body)
            self.assertNotIn("super-secret-value", serialized)
            self.assertNotIn("client_secret", serialized)
            self.assertTrue(str(requests[1].endpoint).endswith("/videos"))
            self.assertIn("thumbnails/set", requests[-1].endpoint)


def _installed_client_secrets(client_id: str = "desktop-client-id") -> dict:
    return {
        "installed": {
            "client_id": client_id,
            "client_secret": "desktop-client-secret",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }


def _token_payload(**overrides) -> dict:
    future_expiry = datetime.now(timezone.utc) + timedelta(hours=1)
    payload = {
        "token": "access-token-value",
        "refresh_token": "refresh-token-value",
        "token_uri": "https://oauth2.googleapis.com/token",
        "client_id": "desktop-client-id",
        "client_secret": "desktop-client-secret",
        "scopes": [
            "https://www.googleapis.com/auth/youtube.upload",
            "https://www.googleapis.com/auth/youtube",
        ],
        "expiry": future_expiry.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    payload.update(overrides)
    return payload


class YouTubeOAuthHelperTests(unittest.TestCase):
    def test_missing_oauth_client_json(self):
        with tempfile.TemporaryDirectory() as raw:
            config = _config(Path(raw))
            with self.assertRaisesRegex(YouTubeCredentialsError, "OAuth client JSON"):
                get_youtube_credentials(config, interactive=False)

    def test_missing_token(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_client_secret.json").write_text(
                json.dumps(_installed_client_secrets()), encoding="utf-8"
            )
            config = _config(tmp)
            with self.assertRaisesRegex(YouTubeCredentialsError, "OAuth token"):
                get_youtube_credentials(config, interactive=False)

    def test_valid_credential_loading(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_client_secret.json").write_text(
                json.dumps(_installed_client_secrets()), encoding="utf-8"
            )
            (tmp / "youtube_token.json").write_text(
                json.dumps(_token_payload()), encoding="utf-8"
            )
            config = _config(tmp)
            credentials = get_youtube_credentials(config, interactive=False)
            self.assertEqual(credentials.token, "access-token-value")
            self.assertEqual(credentials.refresh_token, "refresh-token-value")
            self.assertTrue(credentials.valid)

    def test_token_refresh_handling(self):
        from datetime import datetime, timedelta, timezone

        from google.oauth2.credentials import Credentials

        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_client_secret.json").write_text(
                json.dumps(_installed_client_secrets()), encoding="utf-8"
            )
            expired_at = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
            (tmp / "youtube_token.json").write_text(
                json.dumps(
                    _token_payload(
                        token="expired-access-token",
                        expiry=expired_at.replace("+00:00", "Z"),
                    )
                ),
                encoding="utf-8",
            )
            config = _config(tmp)

            def _refresh(self, _request):
                self.token = "refreshed-access-token"
                self.expiry = datetime.now(timezone.utc) + timedelta(hours=1)

            with mock.patch.object(Credentials, "refresh", autospec=True) as refresh:
                refresh.side_effect = _refresh
                refreshed = get_youtube_credentials(
                    config, interactive=False, request=mock.Mock()
                )
            refresh.assert_called_once()
            saved = json.loads((tmp / "youtube_token.json").read_text(encoding="utf-8"))
            self.assertEqual(refreshed.token, "refreshed-access-token")
            self.assertEqual(saved["token"], "refreshed-access-token")
            self.assertEqual(saved["refresh_token"], "refresh-token-value")

    def test_authenticated_client_creation(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_token.json").write_text(
                json.dumps(_token_payload()), encoding="utf-8"
            )
            config = _config(tmp, client_id="id", client_secret="secret")
            fake_client = object()
            builder = mock.Mock(return_value=fake_client)
            client = build_youtube_client(
                config, interactive=False, discovery_build=builder
            )
            self.assertIs(client, fake_client)
            builder.assert_called_once()
            args, kwargs = builder.call_args
            self.assertEqual(args[:2], ("youtube", "v3"))
            self.assertFalse(kwargs["cache_discovery"])

    def test_channel_verification_is_read_only(self):
        youtube = mock.Mock()
        youtube.channels.return_value.list.return_value.execute.return_value = {
            "items": [
                {
                    "id": "UC-test-channel",
                    "snippet": {
                        "title": "Rahasya Ke Peeche",
                        "customUrl": "@rahasyakepeeche",
                    },
                    "statistics": {"hiddenSubscriberCount": False},
                }
            ]
        }

        def _reject_insert(*_args, **_kwargs):
            raise AssertionError("videos.insert must not be called")

        youtube.videos.return_value.insert.side_effect = _reject_insert
        youtube.thumbnails.return_value.set.side_effect = AssertionError(
            "thumbnails.set must not be called"
        )
        channel = verify_authenticated_channel(youtube_client=youtube)
        self.assertEqual(channel.title, "Rahasya Ke Peeche")
        self.assertEqual(channel.channel_id, "UC-test-channel")
        youtube.channels.return_value.list.assert_called_once_with(
            part="snippet,contentDetails,statistics",
            mine=True,
        )
        youtube.videos.return_value.insert.assert_not_called()

    def test_no_secret_leakage_in_verification_report(self):
        from google.oauth2.credentials import Credentials

        credentials = Credentials.from_authorized_user_info(_token_payload())
        channel = AuthenticatedChannel(
            channel_id="UC-test-channel",
            title="Rahasya Ke Peeche",
            custom_url="@rahasyakepeeche",
            hidden_subscriber_count=False,
        )
        report = format_channel_verification(
            channel,
            token_path=Path("config/youtube_token.json"),
            publishing_enabled=False,
            authorization_completed=True,
        )
        assert_no_secret_leak(report, credentials)
        self.assertNotIn("access-token-value", report)
        self.assertNotIn("refresh-token-value", report)
        self.assertNotIn("desktop-client-secret", report)
        self.assertIn("Rahasya Ke Peeche", report)
        self.assertIn("UC-test-channel", report)

    def test_interactive_flow_stores_token_without_logging_secrets(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_client_secret.json").write_text(
                json.dumps(_installed_client_secrets()), encoding="utf-8"
            )
            config = _config(tmp)
            from google.oauth2.credentials import Credentials

            issued = Credentials.from_authorized_user_info(_token_payload())

            def _run_flow(_flow):
                return issued

            with mock.patch("builtins.print") as printer:
                credentials = get_youtube_credentials(
                    config, interactive=True, run_flow=_run_flow
                )
            self.assertTrue((tmp / "youtube_token.json").is_file())
            self.assertEqual(credentials.refresh_token, "refresh-token-value")
            printed = " ".join(str(call) for call in printer.call_args_list)
            self.assertNotIn("desktop-client-secret", printed)
            self.assertNotIn("access-token-value", printed)
            self.assertNotIn("refresh-token-value", printed)


class YouTubeShortUploadTests(unittest.TestCase):
    def test_upload_short_is_blocked_when_disabled(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(_config(Path(holder.name), enabled=False))
            request = service.build_publish_requests()[1]
            with self.assertRaises(YouTubePublishDisabledError):
                service.upload_short(request)

    def test_upload_short_rejects_longform_request(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(_config(Path(holder.name), enabled=True))
            longform = service.build_publish_requests()[0]
            with self.assertRaisesRegex(YouTubePublishValidationError, "refused kind"):
                service.upload_short(longform)

    def test_upload_short_calls_videos_insert_once_as_private(self):
        holder = _populated_tmp()
        with holder:
            tmp = Path(holder.name)
            (tmp / "youtube_client_secret.json").write_text("{}", encoding="utf-8")
            (tmp / "youtube_token.json").write_text("{}", encoding="utf-8")
            service = YouTubePublishingService(_config(tmp, enabled=True))
            request = [item for item in service.build_publish_requests() if item.kind == "short"][0]
            youtube = mock.Mock()
            insert = youtube.videos.return_value.insert.return_value
            insert.execute.return_value = {"id": "shortVideoId1", "snippet": {"title": request.title}}
            media = object()
            factory = mock.Mock(return_value=media)
            fake_info = mock.Mock()
            with mock.patch.object(service, "inspect_short_media", return_value=fake_info):
                response = service.upload_short(
                    request,
                    youtube_client=youtube,
                    media_upload_factory=factory,
                )
            self.assertEqual(response["id"], "shortVideoId1")
            factory.assert_called_once()
            youtube.videos.return_value.insert.assert_called_once()
            kwargs = youtube.videos.return_value.insert.call_args.kwargs
            self.assertEqual(kwargs["part"], "snippet,status")
            self.assertEqual(kwargs["body"]["status"]["privacyStatus"], "private")
            self.assertEqual(kwargs["body"]["snippet"]["title"], request.title)
            self.assertIs(kwargs["media_body"], media)
            insert.execute.assert_called_once_with(num_retries=0)
            youtube.thumbnails.assert_not_called()

    def test_verify_uploaded_video_checks_private_title(self):
        holder = _populated_tmp()
        with holder:
            service = YouTubePublishingService(_config(Path(holder.name), enabled=False))
            youtube = mock.Mock()
            youtube.videos.return_value.list.return_value.execute.return_value = {
                "items": [
                    {
                        "id": "shortVideoId1",
                        "snippet": {"title": "क्या हर अनोखी घटना चमत्कार होती है?"},
                        "status": {"privacyStatus": "private"},
                    }
                ]
            }
            item = service.verify_uploaded_video(
                "shortVideoId1",
                expected_title="क्या हर अनोखी घटना चमत्कार होती है?",
                youtube_client=youtube,
            )
            self.assertEqual(item["status"]["privacyStatus"], "private")
            youtube.videos.return_value.list.assert_called_once_with(
                part="status,snippet",
                id="shortVideoId1",
            )

    def test_patch_short_records_preserves_longform(self):
        from services.publishing.youtube.manifest import patch_short_youtube_records

        holder = _populated_tmp()
        with holder:
            tmp = Path(holder.name)
            manifest = tmp / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        "publishing_status": "LONGFORM_UPLOADED",
                        "longform": {
                            "youtube_video_id": "_IuVMKzyaeU",
                            "youtube_url": "https://www.youtube.com/watch?v=_IuVMKzyaeU",
                            "upload_status": "UPLOADED",
                            "privacy_status": "private",
                        },
                        "shorts_metadata": [
                            {"index": 1, "upload_status": "NOT_PUBLISHED", "youtube_video_id": None},
                            {"index": 2, "upload_status": "NOT_PUBLISHED", "youtube_video_id": None},
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            patch_short_youtube_records(
                manifest,
                {
                    1: {
                        "youtube_video_id": "aaa",
                        "youtube_url": "https://www.youtube.com/watch?v=aaa",
                        "upload_status": "UPLOADED",
                        "privacy_status": "private",
                    }
                },
            )
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            self.assertEqual(payload["longform"]["youtube_video_id"], "_IuVMKzyaeU")
            self.assertEqual(payload["longform"]["upload_status"], "UPLOADED")
            self.assertEqual(payload["shorts_metadata"][0]["youtube_video_id"], "aaa")
            self.assertEqual(payload["shorts_metadata"][0]["privacy_status"], "private")
            self.assertEqual(payload["shorts_metadata"][1]["upload_status"], "NOT_PUBLISHED")


class YouTubeOAuthDisabledPublishingTests(unittest.TestCase):
    def test_channel_check_allowed_while_publish_stays_blocked(self):
        with tempfile.TemporaryDirectory() as raw:
            tmp = Path(raw)
            (tmp / "youtube_token.json").write_text(
                json.dumps(_token_payload()), encoding="utf-8"
            )
            service = YouTubePublishingService(
                _config(
                    tmp,
                    enabled=False,
                    client_id="id",
                    client_secret="secret",
                    refresh_token="refresh-token-value",
                )
            )
            youtube = mock.Mock()
            youtube.channels.return_value.list.return_value.execute.return_value = {
                "items": [
                    {
                        "id": "UC-test-channel",
                        "snippet": {"title": "Rahasya Ke Peeche"},
                    }
                ]
            }
            channel = verify_authenticated_channel(
                service.config, youtube_client=youtube
            )
            self.assertEqual(channel.channel_id, "UC-test-channel")
            with self.assertRaises(YouTubePublishDisabledError):
                service.publish()


if __name__ == "__main__":
    unittest.main()
