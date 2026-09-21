"""Runway Dev API provider.

Uses documented endpoints only:
- POST /v1/text_to_video
- POST /v1/image_to_video
- GET /v1/tasks/{id}

This module never submits paid work unless VIDEO_GENERATION_ENABLED=true.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin

from config.settings import VideoGenerationConfig, load_video_generation_config
from services.video_generation.provider import (
    VideoGenerationConfigError,
    VideoGenerationDisabledError,
    VideoGenerationError,
    VideoGenerationProvider,
    VideoGenerationRequest,
    VideoGenerationTask,
)


TEXT_TO_VIDEO_PATH = "/v1/text_to_video"
IMAGE_TO_VIDEO_PATH = "/v1/image_to_video"
TASK_PATH = "/v1/tasks/{task_id}"


class RunwayProvider(VideoGenerationProvider):
    name = "runway"

    def __init__(self, config: Optional[VideoGenerationConfig] = None) -> None:
        self.config = config or load_video_generation_config()

    def is_configured(self) -> bool:
        return bool(self.config.api_key)

    def missing_credential_name(self) -> str:
        return "RUNWAY_API_KEY"

    def submit(self, request: VideoGenerationRequest) -> VideoGenerationTask:
        self._require_enabled()
        self._require_key()
        path = TEXT_TO_VIDEO_PATH if request.kind != "image_to_video" else IMAGE_TO_VIDEO_PATH
        payload = self.build_request_payload(request)
        body = self._request_json("POST", path, json_body=payload)
        task_id = str(body.get("id") or "")
        if not task_id:
            raise VideoGenerationError("Runway did not return a task id.")
        return VideoGenerationTask(
            provider=self.name,
            task_id=task_id,
            status=str(body.get("status") or "PENDING"),
            scene_number=request.scene_number,
        )

    def poll(self, task_id: str, scene_number: int = 0) -> VideoGenerationTask:
        self._require_key()
        body = self._request_json("GET", TASK_PATH.format(task_id=task_id))
        output = body.get("output")
        output_url = None
        if isinstance(output, list) and output:
            first = output[0]
            output_url = first if isinstance(first, str) else str(first.get("url", "") or "") or None
        elif isinstance(output, str):
            output_url = output
        return VideoGenerationTask(
            provider=self.name,
            task_id=str(body.get("id") or task_id),
            status=str(body.get("status") or "UNKNOWN"),
            scene_number=scene_number,
            output_url=output_url,
            error=str(body.get("error") or body.get("failure") or "") or None,
        )

    def download(self, task: VideoGenerationTask, destination: Path) -> Path:
        if not task.output_url:
            raise VideoGenerationError("Cannot download a task with no output URL.")
        self._require_key()
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = self._request_bytes(task.output_url)
        destination.write_bytes(content)
        return destination

    def build_request_payload(self, request: VideoGenerationRequest) -> dict[str, Any]:
        prompt = (request.prompt or "").strip()
        if not prompt:
            raise VideoGenerationError("A visual prompt is required.")
        if len(prompt) > 1000:
            prompt = prompt[:1000]
        payload: dict[str, Any] = {
            "model": request.model or self.config.model_id,
            "promptText": prompt,
            "ratio": request.ratio or self.config.ratio,
            "duration": int(request.duration_seconds),
        }
        if request.seed is not None:
            payload["seed"] = request.seed
        if request.kind == "image_to_video":
            if not request.image_uri:
                raise VideoGenerationError("image_to_video requires image_uri.")
            payload["promptImage"] = request.image_uri
        return payload

    def auth_headers(self) -> dict[str, str]:
        self._require_key()
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "X-Runway-Version": self.config.api_version,
            "Content-Type": "application/json",
        }

    def _require_enabled(self) -> None:
        if not self.config.enabled:
            raise VideoGenerationDisabledError(
                "Visual generation is disabled. Leave VIDEO_GENERATION_ENABLED=false "
                "until the scene plan is approved. No Runway request was sent."
            )

    def _require_key(self) -> None:
        if not self.config.api_key:
            raise VideoGenerationConfigError(
                "Missing required configuration: RUNWAY_API_KEY. "
                "Set it in the environment or .env file. "
                "RUNWAYML_API_SECRET is also accepted as an alias."
            )

    def _request_json(
        self,
        method: str,
        path: str,
        json_body: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        url = urljoin(self.config.api_base_url.rstrip("/") + "/", path.lstrip("/"))
        response = self._http(method, url, json_body=json_body, headers=self.auth_headers())
        try:
            payload = response.json()
        except Exception as exc:
            raise VideoGenerationError("Runway returned a non-JSON response.") from exc
        if not isinstance(payload, dict):
            raise VideoGenerationError("Runway JSON response must be an object.")
        return payload

    def _request_bytes(self, url: str) -> bytes:
        response = self._http("GET", url, headers=self.auth_headers())
        return response.content

    def _http(
        self,
        method: str,
        url: str,
        json_body: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> Any:
        try:
            import httpx
        except ImportError as exc:
            raise VideoGenerationError(
                "The httpx package is required to call Runway. "
                "Install it before generating visuals."
            ) from exc
        try:
            response = httpx.request(
                method,
                url,
                json=json_body,
                headers=headers,
                timeout=60.0,
            )
        except httpx.HTTPError as exc:
            raise VideoGenerationError(f"Runway request failed: {exc}") from exc
        if response.status_code >= 400:
            detail = (response.text or "").strip()
            if self.config.api_key:
                detail = detail.replace(self.config.api_key, "[redacted]")
            raise VideoGenerationError(
                f"Runway failed with HTTP {response.status_code}: {detail[:500]}"
            )
        return response
