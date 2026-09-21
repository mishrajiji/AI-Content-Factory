from __future__ import annotations

import json
from pathlib import Path

from config.settings import PROJECT_ROOT
from services.publishing.youtube.metadata import resolve_project_path
from services.publishing.youtube.models import ParsedPublishPackage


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
