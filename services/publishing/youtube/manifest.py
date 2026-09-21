from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from config.settings import PROJECT_ROOT
from services.publishing.youtube.errors import YouTubePublishValidationError
from services.publishing.youtube.metadata import resolve_project_path
from services.publishing.youtube.models import ParsedPublishPackage

_SHORT_PATCH_KEYS = (
    "youtube_video_id",
    "youtube_url",
    "upload_status",
    "privacy_status",
)


def write_youtube_manifest(
    package: ParsedPublishPackage,
    destination: Path | str,
) -> Path:
    path = resolve_project_path(destination)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = package.as_manifest()
    payload["project_root"] = PROJECT_ROOT.as_posix()
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def patch_short_youtube_records(
    destination: Path | str,
    updates: Mapping[int, Mapping[str, Any]],
) -> Path:
    """Patch Short records in an existing manifest. Long-form is left untouched."""
    path = resolve_project_path(destination)
    if not path.is_file():
        raise YouTubePublishValidationError(f"YouTube manifest is missing: {path}")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise YouTubePublishValidationError("YouTube manifest is not a JSON object.")
    records = payload.get("shorts_metadata")
    if not isinstance(records, list):
        raise YouTubePublishValidationError("YouTube manifest is missing shorts_metadata.")

    remaining = {int(index): dict(fields) for index, fields in updates.items()}
    patched: list[dict[str, Any]] = []
    for item in records:
        if not isinstance(item, dict):
            patched.append(item)
            continue
        index = int(item.get("index") or 0)
        if index not in remaining:
            patched.append(item)
            continue
        fields = remaining.pop(index)
        updated = dict(item)
        for key in _SHORT_PATCH_KEYS:
            if key in fields:
                updated[key] = fields[key]
        patched.append(updated)

    if remaining:
        missing = ", ".join(str(index) for index in sorted(remaining))
        raise YouTubePublishValidationError(
            f"Could not find Short records to patch: {missing}."
        )

    payload["shorts_metadata"] = patched
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return path
