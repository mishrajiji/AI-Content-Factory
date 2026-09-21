"""Leonardo.Ai production API provider.

Uses current documented endpoints:
- GET  /api/rest/v1/me
- POST /api/rest/v2/generations
- GET  /api/rest/v1/generations/{id}

Web-app Fast Tokens are not treated as API credit. This module never
submits paid work unless a caller explicitly allows it after a balance check.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urljoin

from config.settings import VideoGenerationConfig, load_project_env, load_video_generation_config
from services.video_generation.provider import (
    InsufficientQuotaError,
    VideoGenerationConfigError,
    VideoGenerationDisabledError,
    VideoGenerationError,
    VideoGenerationProvider,
    VideoGenerationRequest,
    VideoGenerationTask,
)


ME_PATH = "/me"
GENERATIONS_PATH = "/generations"
GENERATION_PATH = "/generations/{generation_id}"
CINEMATIC_STYLE_ID = "a5632c7c-ddbb-4e2f-ba34-8456ab3ac436"
# Observed costs from validated Phoenix FAST 1280x720 and Motion 2.0 Fast
# RESOLUTION_480 tests. Used only when the pricing calculator returns no cost.
OBSERVED_PHOENIX_FAST_TOKENS = 10.0
OBSERVED_PHOENIX_FAST_DOLLARS = 0.015
OBSERVED_MOTION_FAST_480_TOKENS = 70.0
OBSERVED_MOTION_FAST_480_DOLLARS = 0.1047
PROBE_PROMPT = (
    "Photoreal cinematic documentary still, 16:9. Contemporary Indian setting. "
    "Ordinary people of mixed ages in everyday clothing pause in an urban "
    "neighborhood at dusk, looking toward an ambiguous distant light that could "
    "be practical lamps, weather, or something unexplained. Mysterious but "
    "restrained YouTube documentary/explainer style, realistic faces, muted gold "
    "and teal practical lighting, no miracle glow, no religious spectacle, no "
    "temple as proof, no text, no watermark, no logos, no caption."
)


@dataclass(frozen=True)
class LeonardoAccountStatus:
    """Account fields needed to decide whether generation is free-to-run."""

    authenticated: bool
    web_subscription_tokens: float
    web_paid_tokens: float
    api_subscription_tokens: float
    api_paid_tokens: float
    api_concurrency_slots: int
    web_token_renewal: Optional[str] = None
    api_plan_renewal: Optional[str] = None
    notes: tuple[str, ...] = ()

    @property
    def api_balance(self) -> float:
        return max(self.api_paid_tokens, 0.0) + max(self.api_subscription_tokens, 0.0)

    @property
    def web_balance(self) -> float:
        return max(self.web_subscription_tokens, 0.0) + max(self.web_paid_tokens, 0.0)

    def has_usable_api_balance(self) -> bool:
        return self.authenticated and self.api_balance > 0

    def image_generation_without_payment(self) -> bool:
        return self.has_usable_api_balance()

    def video_generation_without_payment(self) -> bool:
        # Video uses the same API credit pool; there is no separate free video quota.
        return self.has_usable_api_balance()


@dataclass(frozen=True)
class LeonardoCostEstimate:
    """Token/dollar estimate for a production batch. Never triggers generation."""

    image_count: int
    motion_count: int
    local_asset_count: int
    tokens_per_image: Optional[float]
    tokens_per_motion: Optional[float]
    dollars_per_image: Optional[float]
    dollars_per_motion: Optional[float]
    estimated_api_tokens: Optional[float]
    estimated_dollars: Optional[float]
    source: str
    calculable: bool
    notes: tuple[str, ...] = ()


@dataclass(frozen=True)
class LeonardoBudgetCheck:
    estimate: LeonardoCostEstimate
    api_balance: float
    sufficient: bool
    blocked_reason: Optional[str] = None


def _as_float(value: Any) -> float:
    if value is None or value == "":
        return 0.0
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _as_int(value: Any) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def parse_account_status(payload: Any) -> LeonardoAccountStatus:
    """Parse GET /me. Web tokens are recorded but never treated as API credit."""
    if not isinstance(payload, dict):
        raise VideoGenerationError("Leonardo /me response must be an object.")
    details = payload.get("user_details")
    row: dict[str, Any]
    if isinstance(details, list) and details:
        first = details[0]
        row = first if isinstance(first, dict) else {}
    elif isinstance(details, dict):
        row = details
    else:
        row = payload

    notes = [
        "Leonardo API billing is separate from web-app Fast Tokens.",
        "subscriptionTokens/paidTokens are web-app balances and cannot pay for API calls.",
        "apiPaidTokens/apiSubscriptionTokens are the only balances treated as API-usable.",
    ]
    status = LeonardoAccountStatus(
        authenticated=True,
        web_subscription_tokens=_as_float(row.get("subscriptionTokens")),
        web_paid_tokens=_as_float(row.get("paidTokens")),
        api_subscription_tokens=_as_float(row.get("apiSubscriptionTokens")),
        api_paid_tokens=_as_float(row.get("apiPaidTokens")),
        api_concurrency_slots=_as_int(row.get("apiConcurrencySlots")),
        web_token_renewal=str(row.get("tokenRenewalDate") or "") or None,
        api_plan_renewal=str(row.get("apiPlanTokenRenewalDate") or "") or None,
        notes=tuple(notes),
    )
    if status.web_balance > 0 and not status.has_usable_api_balance():
        notes.append(
            "Web-app tokens are present, but API generation is blocked until API credit exists."
        )
        status = LeonardoAccountStatus(
            authenticated=status.authenticated,
            web_subscription_tokens=status.web_subscription_tokens,
            web_paid_tokens=status.web_paid_tokens,
            api_subscription_tokens=status.api_subscription_tokens,
            api_paid_tokens=status.api_paid_tokens,
            api_concurrency_slots=status.api_concurrency_slots,
            web_token_renewal=status.web_token_renewal,
            api_plan_renewal=status.api_plan_renewal,
            notes=tuple(notes),
        )
    return status


def extract_generation_id(payload: Any) -> str:
    if not isinstance(payload, dict):
        raise VideoGenerationError("Leonardo generation response must be an object.")
    candidates = [
        payload.get("generationId"),
        payload.get("id"),
    ]
    nested = payload.get("sdGenerationJob") or payload.get("generate") or payload.get("generation")
    if isinstance(nested, dict):
        candidates.extend([nested.get("generationId"), nested.get("id")])
    for candidate in candidates:
        if candidate:
            return str(candidate)
    raise VideoGenerationError("Leonardo did not return a generation id.")


def extract_api_cost(payload: Any) -> Optional[str]:
    if not isinstance(payload, dict):
        return None
    sources = [
        payload,
        payload.get("sdGenerationJob"),
        payload.get("generate"),
        payload.get("motionVideoGenerationJob"),
        payload.get("generations_by_pk"),
        payload.get("generation"),
    ]
    for source in sources:
        if not isinstance(source, dict):
            continue
        cost = source.get("cost")
        if isinstance(cost, dict):
            amount = cost.get("amount")
            unit = cost.get("unit") or "DOLLARS"
            if amount is not None and str(amount).strip() != "":
                return f"{amount} {unit}"
        credit = source.get("apiCreditCost")
        if credit is not None and str(credit).strip() != "":
            return f"{credit} API_CREDITS"
    return None


def extract_generated_image_id(payload: Any) -> str:
    """Return the first generated image UUID from GET /generations/{id}."""
    if not isinstance(payload, dict):
        raise VideoGenerationError("Leonardo generation response must be an object.")
    body = payload.get("generations_by_pk") or payload.get("generation") or payload
    if not isinstance(body, dict):
        raise VideoGenerationError("Leonardo generation payload is missing image data.")
    images = body.get("generated_images") or body.get("images") or body.get("generated")
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, dict) and first.get("id"):
            return str(first["id"])
    raise VideoGenerationError("Leonardo generation did not include a generated image id.")


def extract_output_url(payload: Any) -> Optional[str]:
    if not isinstance(payload, dict):
        return None
    body = payload.get("generations_by_pk") or payload.get("generation") or payload
    if not isinstance(body, dict):
        return None
    images = body.get("generated_images") or body.get("images") or body.get("generated")
    if isinstance(images, list) and images:
        first = images[0]
        if isinstance(first, str) and first.startswith("http"):
            return first
        if isinstance(first, dict):
            for key in ("motionMP4URL", "url", "imageUrl", "src"):
                value = first.get(key)
                if value and str(value).startswith("http"):
                    return str(value)
    videos = body.get("generated_videos") or body.get("videos")
    if isinstance(videos, list) and videos:
        first = videos[0]
        if isinstance(first, dict) and first.get("url"):
            return str(first["url"])
        if isinstance(first, str) and first.startswith("http"):
            return first
    return None


def extract_status(payload: Any, fallback: str = "UNKNOWN") -> str:
    if not isinstance(payload, dict):
        return fallback
    body = payload.get("generations_by_pk") or payload.get("generation") or payload
    if isinstance(body, dict) and body.get("status"):
        return str(body["status"])
    if payload.get("status"):
        return str(payload["status"])
    return fallback


class LeonardoProvider(VideoGenerationProvider):
    name = "leonardo"

    def __init__(self, config: Optional[VideoGenerationConfig] = None) -> None:
        self.config = config or load_video_generation_config()
        self.last_api_cost: Optional[str] = None
        self._api_key = self._resolve_api_key()

    def _resolve_api_key(self) -> Optional[str]:
        load_project_env()
        env_key = (os.getenv("LEONARDO_API_KEY") or "").strip()
        if env_key:
            return env_key
        if self.config.provider == "leonardo" and self.config.api_key:
            return self.config.api_key
        return None

    def is_configured(self) -> bool:
        return bool(self._api_key)

    def missing_credential_name(self) -> str:
        return "LEONARDO_API_KEY"

    def get_account_status(self) -> LeonardoAccountStatus:
        self._require_key()
        payload = self._request_json("GET", ME_PATH, base_url=self._user_base())
        return parse_account_status(payload)

    def require_free_api_balance(self, status: Optional[LeonardoAccountStatus] = None) -> LeonardoAccountStatus:
        account = status or self.get_account_status()
        if not account.has_usable_api_balance():
            raise InsufficientQuotaError(
                "Leonardo API has no usable free/trial balance. "
                "Web-app Fast Tokens cannot pay for API calls. "
                "No generation was submitted and no plan was purchased."
            )
        return account

    def submit(self, request: VideoGenerationRequest) -> VideoGenerationTask:
        self._require_enabled()
        self._require_key()
        self.require_free_api_balance()
        payload = self.build_request_payload(request)
        body = self._request_json("POST", GENERATIONS_PATH, json_body=payload)
        return VideoGenerationTask(
            provider=self.name,
            task_id=extract_generation_id(body),
            status="PENDING",
            scene_number=request.scene_number,
        )

    def poll(self, task_id: str, scene_number: int = 0) -> VideoGenerationTask:
        self._require_key()
        body = self._request_json(
            "GET",
            GENERATION_PATH.format(generation_id=task_id),
            base_url=self._user_base(),
        )
        error = None
        status = extract_status(body)
        if status.upper() in {"FAILED", "ERROR"}:
            error = "Leonardo generation failed."
        return VideoGenerationTask(
            provider=self.name,
            task_id=task_id,
            status=status,
            scene_number=scene_number,
            output_url=extract_output_url(body),
            error=error,
        )

    def download(self, task: VideoGenerationTask, destination: Path) -> Path:
        if not task.output_url:
            raise VideoGenerationError("Cannot download a task with no output URL.")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        content = self._request_bytes(task.output_url)
        destination.write_bytes(content)
        return destination

    def generate_still_if_free(
        self,
        prompt: str,
        destination: Path,
        *,
        poll_seconds: float = 2.0,
        timeout_seconds: float = 90.0,
    ) -> VideoGenerationTask:
        """Generate one still only when API credit already exists. Never buys credits."""
        self._require_key()
        self.require_free_api_balance()
        payload = self.build_image_payload(prompt)
        body = self._request_json("POST", GENERATIONS_PATH, json_body=payload)
        task_id = extract_generation_id(body)
        self.last_api_cost = extract_api_cost(body)
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            task = self.poll(task_id)
            if task.status.upper() in {"COMPLETE", "COMPLETED", "SUCCESS"}:
                if not task.output_url:
                    raise VideoGenerationError("Leonardo completed without an image URL.")
                path = self.download(task, destination)
                return VideoGenerationTask(
                    provider=self.name,
                    task_id=task_id,
                    status=task.status,
                    scene_number=0,
                    output_url=task.output_url,
                    local_path=path,
                )
            if task.status.upper() in {"FAILED", "ERROR"}:
                raise VideoGenerationError(task.error or "Leonardo image generation failed.")
            time.sleep(poll_seconds)
        raise VideoGenerationError("Timed out waiting for Leonardo image generation.")

    def generate_motion_if_free(
        self,
        request: VideoGenerationRequest,
        destination: Path,
        *,
        poll_seconds: float = 3.0,
        timeout_seconds: float = 300.0,
    ) -> VideoGenerationTask:
        """Generate one Motion clip only when API credit already exists. Never buys credits."""
        self._require_key()
        self.require_free_api_balance()
        payload = self.build_motion_payload(request)
        body = self._request_json("POST", GENERATIONS_PATH, json_body=payload)
        task_id = extract_generation_id(body)
        self.last_api_cost = extract_api_cost(body)
        deadline = time.time() + timeout_seconds
        while time.time() < deadline:
            task = self.poll(task_id, scene_number=request.scene_number)
            if task.status.upper() in {"COMPLETE", "COMPLETED", "SUCCESS"}:
                if not task.output_url:
                    raise VideoGenerationError("Leonardo completed without a video URL.")
                path = self.download(task, destination)
                return VideoGenerationTask(
                    provider=self.name,
                    task_id=task_id,
                    status=task.status,
                    scene_number=request.scene_number,
                    output_url=task.output_url,
                    local_path=path,
                )
            if task.status.upper() in {"FAILED", "ERROR"}:
                raise VideoGenerationError(task.error or "Leonardo video generation failed.")
            time.sleep(poll_seconds)
        raise VideoGenerationError("Timed out waiting for Leonardo video generation.")

    def estimate_motion_video_cost(self, *, resolution: str = "RESOLUTION_480") -> Optional[str]:
        """Query the pricing calculator. Does not submit a generation or purchase credit."""
        return self._pricing_calculator_cost(
            "MOTION_VIDEO_GENERATION",
            {"MOTION_VIDEO_GENERATION": {"resolution": resolution}},
        )

    def estimate_image_cost(self) -> Optional[str]:
        """Query the pricing calculator for Phoenix stills. Does not generate."""
        mode = (self.config.image_mode or "FAST").upper()
        return self._pricing_calculator_cost(
            "IMAGE_GENERATION",
            {
                "IMAGE_GENERATION": {
                    "imageCount": 1,
                    "inferenceSteps": 1 if mode == "FAST" else 8,
                    "imageHeight": self._multiple_of_eight(self.config.height),
                    "imageWidth": self._multiple_of_eight(self.config.width),
                    "promptEnhance": False,
                    "alchemy": False,
                    "promptMagic": False,
                    "photoReal": False,
                }
            },
        )

    def estimate_production_cost(
        self,
        *,
        image_count: int,
        motion_count: int,
        local_asset_count: int = 0,
    ) -> LeonardoCostEstimate:
        """Estimate API spend for a production batch. Does not generate or buy credit."""
        notes: list[str] = [
            "Motion graphics, text overlays, and reused assets are local and cost 0 API tokens.",
            "Pricing-calculator results are preferred when present; otherwise observed test costs are used.",
        ]
        calculator_image = self._try_calculator_tokens_and_dollars(self.estimate_image_cost)
        calculator_motion = self._try_calculator_tokens_and_dollars(
            lambda: self.estimate_motion_video_cost(resolution=self.config.motion_mode)
        )
        image_tokens = calculator_image[0]
        image_dollars = calculator_image[1]
        motion_tokens = calculator_motion[0]
        motion_dollars = calculator_motion[1]
        sources: list[str] = []
        if image_tokens is None:
            image_tokens = OBSERVED_PHOENIX_FAST_TOKENS
            image_dollars = OBSERVED_PHOENIX_FAST_DOLLARS
            sources.append("observed_phoenix_fast")
            notes.append(
                "Leonardo pricing calculator did not return a Phoenix still cost; "
                "using the validated FAST 1280x720 test (10 API tokens / $0.015)."
            )
        else:
            sources.append("pricing-calculator-image")
        if motion_tokens is None:
            motion_tokens = OBSERVED_MOTION_FAST_480_TOKENS
            motion_dollars = OBSERVED_MOTION_FAST_480_DOLLARS
            sources.append("observed_motion_fast_480")
            notes.append(
                "Leonardo pricing calculator did not return a Motion 2.0 Fast cost; "
                "using the validated RESOLUTION_480 test (70 API tokens / $0.1047)."
            )
        else:
            sources.append("pricing-calculator-motion")

        estimated_tokens = (image_count * image_tokens) + (motion_count * motion_tokens)
        estimated_dollars = None
        if image_dollars is not None and motion_dollars is not None:
            estimated_dollars = (image_count * image_dollars) + (motion_count * motion_dollars)
        return LeonardoCostEstimate(
            image_count=image_count,
            motion_count=motion_count,
            local_asset_count=local_asset_count,
            tokens_per_image=image_tokens,
            tokens_per_motion=motion_tokens,
            dollars_per_image=image_dollars,
            dollars_per_motion=motion_dollars,
            estimated_api_tokens=estimated_tokens,
            estimated_dollars=estimated_dollars,
            source="+".join(sources) if sources else "unknown",
            calculable=True,
            notes=tuple(notes),
        )

    def check_production_budget(
        self,
        *,
        image_count: int,
        motion_count: int,
        local_asset_count: int = 0,
        account: Optional[LeonardoAccountStatus] = None,
    ) -> LeonardoBudgetCheck:
        """Compare estimated batch cost with API balance. Never generates or purchases."""
        status = account or self.require_free_api_balance()
        estimate = self.estimate_production_cost(
            image_count=image_count,
            motion_count=motion_count,
            local_asset_count=local_asset_count,
        )
        estimated_tokens = estimate.estimated_api_tokens or 0.0
        sufficient = status.api_balance >= estimated_tokens
        blocked = None
        if not sufficient:
            blocked = (
                "Estimated Leonardo API cost exceeds available API balance. "
                f"Need about {estimated_tokens:.1f} API tokens for "
                f"{image_count} Phoenix stills and {motion_count} Motion 2.0 Fast clips; "
                f"available API balance is {status.api_balance:.1f}. "
                "Batch was not started. No credits were purchased."
            )
        return LeonardoBudgetCheck(
            estimate=estimate,
            api_balance=status.api_balance,
            sufficient=sufficient,
            blocked_reason=blocked,
        )

    def require_production_budget(
        self,
        *,
        image_count: int,
        motion_count: int,
        local_asset_count: int = 0,
        account: Optional[LeonardoAccountStatus] = None,
    ) -> LeonardoBudgetCheck:
        check = self.check_production_budget(
            image_count=image_count,
            motion_count=motion_count,
            local_asset_count=local_asset_count,
            account=account,
        )
        if not check.sufficient:
            raise InsufficientQuotaError(
                check.blocked_reason or "Insufficient Leonardo API balance."
            )
        return check

    def _pricing_calculator_cost(
        self,
        service: str,
        service_params: dict[str, Any],
    ) -> Optional[str]:
        self._require_key()
        body = self._request_json(
            "POST",
            "/pricing-calculator",
            json_body={"service": service, "serviceParams": service_params},
            base_url=self._user_base(),
        )
        nested = body.get("calculateProductionApiServiceCost")
        if isinstance(nested, dict) and nested.get("cost") is not None:
            return f"{nested['cost']} API_CREDITS"
        return extract_api_cost(body)

    def _try_calculator_tokens_and_dollars(
        self,
        fetcher: Any,
    ) -> tuple[Optional[float], Optional[float]]:
        try:
            raw = fetcher()
        except VideoGenerationError:
            return (None, None)
        return parse_cost_tokens_and_dollars(raw)

    def build_request_payload(self, request: VideoGenerationRequest) -> dict[str, Any]:
        kind = (request.kind or "text_to_video").strip().lower()
        if kind in {"text_to_image", "image"}:
            return self.build_image_payload(request.prompt, seed=request.seed)
        if kind in {"text_to_video", "image_to_video", "motion"}:
            return self.build_motion_payload(request)
        raise VideoGenerationError(f"Unsupported Leonardo generation kind: {kind}")

    def build_image_payload(
        self,
        prompt: str,
        *,
        seed: Optional[int] = None,
        quantity: int = 1,
    ) -> dict[str, Any]:
        cleaned = (prompt or "").strip()
        if not cleaned:
            raise VideoGenerationError("A visual prompt is required.")
        if len(cleaned) > 2000:
            cleaned = cleaned[:2000]
        width = self._multiple_of_eight(self.config.width)
        height = self._multiple_of_eight(self.config.height)
        parameters: dict[str, Any] = {
            "prompt": cleaned,
            "width": width,
            "height": height,
            "quantity": quantity,
            "mode": (self.config.image_mode or "FAST").upper(),
            "prompt_enhance": "OFF",
            "style_ids": [self.config.style_id or CINEMATIC_STYLE_ID],
            "negative_prompt": (
                "text, caption, watermark, logo, signature, cartoon, anime, "
                "CGI deity, temple spectacle, unreadable letters"
            ),
        }
        if seed is not None:
            parameters["seed"] = seed
        return {
            "model": request_model(self.config.model_id),
            "public": False,
            "parameters": parameters,
        }

    def build_motion_payload(self, request: VideoGenerationRequest) -> dict[str, Any]:
        prompt = (request.prompt or "").strip()
        if not prompt:
            raise VideoGenerationError("A visual prompt is required.")
        # Lowest-cost documented Motion 2.0 Fast 16:9 quality is 832x480.
        parameters: dict[str, Any] = {
            "prompt": prompt[:2000],
            "quantity": 1,
            "width": self.config.motion_width,
            "height": self.config.motion_height,
            "mode": (self.config.motion_mode or "RESOLUTION_480").upper(),
            "prompt_enhance": "OFF",
            "frame_interpolation": True,
            "negative_prompt": (
                "text, caption, watermark, logo, signature, cartoon, anime, "
                "fantasy glow, CGI effects, new characters, scene change"
            ),
        }
        if request.kind == "image_to_video":
            if not request.image_uri:
                raise VideoGenerationError("image_to_video requires image_uri.")
            parameters["guidances"] = {
                "start_frame": [
                    {
                        "image": {
                            "id": request.image_uri,
                            "type": "GENERATED",
                        }
                    }
                ]
            }
        return {
            "model": self.config.motion_model_id or "motion_2.0-fast",
            "public": False,
            "parameters": parameters,
        }

    def auth_headers(self) -> dict[str, str]:
        self._require_key()
        return {
            "Authorization": f"Bearer {self._api_key}",
            "accept": "application/json",
            "content-type": "application/json",
        }

    def _user_base(self) -> str:
        return self.config.user_api_base_url or "https://cloud.leonardo.ai/api/rest/v1"

    def _multiple_of_eight(self, value: int) -> int:
        return max(32, int(value) - (int(value) % 8))

    def _require_enabled(self) -> None:
        if not self.config.enabled:
            raise VideoGenerationDisabledError(
                "Visual generation is disabled. Leave VIDEO_GENERATION_ENABLED=false "
                "until a free-quota check passes and a generation is approved. "
                "No Leonardo request was sent."
            )

    def _require_key(self) -> None:
        if not self._api_key:
            raise VideoGenerationConfigError(
                "Missing required configuration: LEONARDO_API_KEY. "
                "Set it in the environment or .env file."
            )

    def _request_json(
        self,
        method: str,
        path: str,
        json_body: Optional[dict[str, Any]] = None,
        base_url: Optional[str] = None,
    ) -> dict[str, Any]:
        root = (base_url or self.config.api_base_url).rstrip("/")
        url = urljoin(root + "/", path.lstrip("/"))
        response = self._http(method, url, json_body=json_body, headers=self.auth_headers())
        try:
            payload = response.json()
        except Exception as exc:
            raise VideoGenerationError("Leonardo returned a non-JSON response.") from exc
        if not isinstance(payload, dict):
            raise VideoGenerationError("Leonardo JSON response must be an object.")
        return payload

    def _request_bytes(self, url: str) -> bytes:
        response = self._http("GET", url, headers={"accept": "*/*"})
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
                "The httpx package is required to call Leonardo. "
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
            raise VideoGenerationError(f"Leonardo request failed: {exc}") from exc
        if response.status_code >= 400:
            detail = (response.text or "").strip()
            if self._api_key:
                detail = detail.replace(self._api_key, "[redacted]")
            raise VideoGenerationError(
                f"Leonardo failed with HTTP {response.status_code}: {detail[:500]}"
            )
        return response


def request_model(model_id: str) -> str:
    cleaned = (model_id or "").strip()
    if cleaned.startswith("phoenix") or cleaned == "phoenix-v1.0":
        return "phoenix-v1.0"
    return cleaned or "phoenix-v1.0"


def parse_cost_tokens_and_dollars(raw: Optional[str]) -> tuple[Optional[float], Optional[float]]:
    if not raw or not str(raw).strip():
        return (None, None)
    text = str(raw).strip()
    amount_text = text.split()[0]
    try:
        amount = float(amount_text)
    except ValueError:
        return (None, None)
    upper = text.upper()
    if "API_CREDIT" in upper or "TOKEN" in upper:
        return (amount, None)
    if "DOLLAR" in upper or "$" in text:
        return (None, amount)
    return (amount, None)
