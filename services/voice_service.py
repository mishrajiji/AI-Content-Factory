"""Provider-specific text-to-speech implementation (ElevenLabs)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Dict, Optional


TTS_API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"

# Quality Hindi TTS with language enforcement. Premade voices can use this
# on free-tier keys; Voice Library Hindi narrators require a paid plan.
DEFAULT_MODEL_ID = "eleven_turbo_v2_5"
DEFAULT_OUTPUT_FORMAT = "mp3_44100_128"
DEFAULT_LANGUAGE_CODE = "hi"
DEFAULT_SPEED = 1.0
DEFAULT_STABILITY = 0.55
DEFAULT_SIMILARITY = 0.75
DEFAULT_STYLE = 0.0
DEFAULT_SPEAKER_BOOST = True
DEFAULT_TEXT_NORMALIZATION = "auto"

# eleven_turbo_v2_5 / flash_v2.5 typically allow 40k characters per request.
MODEL_CHAR_LIMITS = {
    "eleven_multilingual_v2": 10000,
    "eleven_turbo_v2_5": 40000,
    "eleven_flash_v2_5": 40000,
    "eleven_v3": 5000,
}

# Targeted TTS-safe aliases. Applied only as whole words/phrases so meaning
# is unchanged. Hindi TTS with language_code=hi otherwise reads Latin tokens
# as English or as accidental Hindi romanization.
# Longer phrases first so they are not split by single-word rules.
PRONUNCIATION_ALIASES = (
    # Proper names
    (re.compile(r"\bLourdes\b", re.IGNORECASE), "लूर्द"),  # not "Lord-ess"
    (re.compile(r"\bF[aá]tima\b", re.IGNORECASE), "फातिमा"),  # not English "FAT-ih-ma"
    # Acronyms and romanized Hindi that look like English
    (re.compile(r"\bSTEP\b"), "'S'.'T'.'E'.'P'"),  # not the English word "step"
    (re.compile(r"\bsiddh\b"), "सिद्ध"),  # "proven"; Latin form is often read as "Sid"
    # Multi-word English technical terms (V1/V2 scripts)
    (re.compile(r"\bargument from ignorance\b", re.IGNORECASE), "आर्ग्यूमेंट फ्रॉम इग्नोरेंस"),
    (re.compile(r"\bregression to the mean\b", re.IGNORECASE), "रिग्रेशन टू द मीन"),
    (re.compile(r"\bAmerican Heart Journal\b", re.IGNORECASE), "अमेरिकन हार्ट जर्नल"),
    (re.compile(r"\bheart bypass surgery\b", re.IGNORECASE), "हार्ट बायपास सर्जरी"),
    (re.compile(r"\bMiracle of the Sun\b", re.IGNORECASE), "मिरेकल ऑफ द सन"),
    (re.compile(r"\bintercessory prayer\b", re.IGNORECASE), "इंटरसेसरी प्रेयर"),
    (re.compile(r"\bconfirmation bias\b", re.IGNORECASE), "कन्फर्मेशन बायस"),
    (re.compile(r"\bagency detection\b", re.IGNORECASE), "एजेंसी डिटेक्शन"),
    (re.compile(r"\bselection effect\b", re.IGNORECASE), "सिलेक्शन इफेक्ट"),
    (re.compile(r"\bplacebo effect\b", re.IGNORECASE), "प्लासिबो इफेक्ट"),
    (re.compile(r"\brandomized study\b", re.IGNORECASE), "रैंडमाइज्ड स्टडी"),
    (re.compile(r"\boptical effects\b", re.IGNORECASE), "ऑप्टिकल इफेक्ट्स"),
    (re.compile(r"\bCatholic Church\b", re.IGNORECASE), "कैथोलिक चर्च"),
    (re.compile(r"\bpersonal experience\b", re.IGNORECASE), "पर्सनल एक्सपीरियंस"),
    (re.compile(r"\bnatural explanations\b", re.IGNORECASE), "नेचुरल एक्सप्लनेशन्स"),
    (re.compile(r"\bcontrolled demonstration\b", re.IGNORECASE), "कंट्रोल्ड डेमोंस्ट्रेशन"),
    (re.compile(r"\bcontrolled recording\b", re.IGNORECASE), "कंट्रोल्ड रिकॉर्डिंग"),
    (re.compile(r"\bprayer research\b", re.IGNORECASE), "प्रेयर रिसर्च"),
    (re.compile(r"\bmedical review\b", re.IGNORECASE), "मेडिकल रिव्यू"),
    (re.compile(r"\bmedical recovery\b", re.IGNORECASE), "मेडिकल रिकवरी"),
    (re.compile(r"\bcomparison groups\b", re.IGNORECASE), "कंपैरिजन ग्रुप्स"),
    # Single-word English technical terms that Hindi TTS commonly mangles
    (re.compile(r"\bapophenia\b", re.IGNORECASE), "अपोफेनिया"),
    (re.compile(r"\bpsychology\b", re.IGNORECASE), "साइकोलॉजी"),
    (re.compile(r"\bskeptics\b", re.IGNORECASE), "स्केप्टिक्स"),
    (re.compile(r"\bagnostic\b", re.IGNORECASE), "एग्नॉस्टिक"),
    (re.compile(r"\blaboratory\b", re.IGNORECASE), "लैबोरेटरी"),
    (re.compile(r"\bdiagnosis\b", re.IGNORECASE), "डायग्नोसिस"),
    (re.compile(r"\bunexplained\b", re.IGNORECASE), "अनएक्सप्लेंड"),
    (re.compile(r"\bextraordinary\b", re.IGNORECASE), "एक्स्ट्राऑर्डिनरी"),
)


class VoiceConfigError(ValueError):
    """Raised when required TTS configuration is missing or invalid."""


def _require(value: str, name: str) -> str:
    cleaned = (value or "").strip()
    if not cleaned:
        raise VoiceConfigError(
            f"Missing required configuration: {name}. "
            "Set it in the environment or .env file."
        )
    return cleaned


def _optional(value: Optional[str]) -> Optional[str]:
    cleaned = (value or "").strip()
    return cleaned or None


def _parse_float(raw: Optional[str], default: float, name: str, minimum: float, maximum: float) -> float:
    if raw is None or not str(raw).strip():
        return default
    try:
        value = float(str(raw).strip())
    except ValueError as exc:
        raise VoiceConfigError(f"{name} must be a number.") from exc
    if value < minimum or value > maximum:
        raise VoiceConfigError(f"{name} must be between {minimum} and {maximum}.")
    return value


def _parse_bool(raw: Optional[str], default: bool) -> bool:
    if raw is None or not str(raw).strip():
        return default
    normalized = str(raw).strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise VoiceConfigError("ELEVENLABS_USE_SPEAKER_BOOST must be true or false.")


def load_voice_config() -> Dict[str, Any]:
    """Load TTS settings from the environment. Never logs secrets."""
    api_key = _require(os.getenv("ELEVENLABS_API_KEY", ""), "ELEVENLABS_API_KEY")
    voice_id = _require(os.getenv("ELEVENLABS_VOICE_ID", ""), "ELEVENLABS_VOICE_ID")
    model_id = _require(
        os.getenv("ELEVENLABS_MODEL_ID", DEFAULT_MODEL_ID),
        "ELEVENLABS_MODEL_ID",
    )
    output_format = _require(
        os.getenv("ELEVENLABS_OUTPUT_FORMAT", DEFAULT_OUTPUT_FORMAT),
        "ELEVENLABS_OUTPUT_FORMAT",
    )
    language_code = _optional(os.getenv("ELEVENLABS_LANGUAGE_CODE", DEFAULT_LANGUAGE_CODE))
    text_normalization = (
        _optional(os.getenv("ELEVENLABS_APPLY_TEXT_NORMALIZATION", DEFAULT_TEXT_NORMALIZATION))
        or DEFAULT_TEXT_NORMALIZATION
    )
    dictionary_id = _optional(os.getenv("ELEVENLABS_PRONUNCIATION_DICTIONARY_ID", ""))
    dictionary_version = _optional(
        os.getenv("ELEVENLABS_PRONUNCIATION_DICTIONARY_VERSION_ID", "")
    )

    return {
        "api_key": api_key,
        "voice_id": voice_id,
        "model_id": model_id,
        "output_format": output_format,
        "language_code": language_code,
        "speed": _parse_float(
            os.getenv("ELEVENLABS_VOICE_SPEED"), DEFAULT_SPEED, "ELEVENLABS_VOICE_SPEED", 0.7, 1.2
        ),
        "stability": _parse_float(
            os.getenv("ELEVENLABS_VOICE_STABILITY"),
            DEFAULT_STABILITY,
            "ELEVENLABS_VOICE_STABILITY",
            0.0,
            1.0,
        ),
        "similarity_boost": _parse_float(
            os.getenv("ELEVENLABS_VOICE_SIMILARITY"),
            DEFAULT_SIMILARITY,
            "ELEVENLABS_VOICE_SIMILARITY",
            0.0,
            1.0,
        ),
        "style": _parse_float(
            os.getenv("ELEVENLABS_VOICE_STYLE"), DEFAULT_STYLE, "ELEVENLABS_VOICE_STYLE", 0.0, 1.0
        ),
        "use_speaker_boost": _parse_bool(
            os.getenv("ELEVENLABS_USE_SPEAKER_BOOST"), DEFAULT_SPEAKER_BOOST
        ),
        "apply_text_normalization": text_normalization,
        "pronunciation_dictionary_id": dictionary_id,
        "pronunciation_dictionary_version_id": dictionary_version,
    }


def validate_voice_config() -> Dict[str, Any]:
    """Validate configuration without calling the provider."""
    return load_voice_config()


def preprocess_script_for_tts(text: str) -> str:
    """Apply speech-only transforms. Does not rewrite meaning or the file on disk."""
    if not (text or "").strip():
        return text

    prepared = text.replace("\r\n", "\n").replace("\r", "\n")
    # Keep a single line break between paragraphs; extra blank lines create long pauses.
    prepared = re.sub(r"\n{2,}", "\n", prepared)

    for pattern, alias in PRONUNCIATION_ALIASES:
        prepared = pattern.sub(alias, prepared)

    return prepared.strip() + "\n"


def _redact(message: str, api_key: str) -> str:
    return (message or "").replace(api_key, "[redacted]")


def synthesize_speech(text: str, output_path: Path) -> Path:
    """Convert text to speech with ElevenLabs and write an audio file."""
    if not (text or "").strip():
        raise VoiceConfigError("Cannot generate voice: input text is empty.")

    config = load_voice_config()
    tts_text = preprocess_script_for_tts(text)

    char_limit = MODEL_CHAR_LIMITS.get(config["model_id"])
    if char_limit and len(tts_text) > char_limit:
        raise VoiceConfigError(
            f"Script is {len(tts_text)} characters; {config['model_id']} "
            f"supports up to {char_limit} per request."
        )

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    url = TTS_API_URL.format(voice_id=config["voice_id"])
    headers = {
        "xi-api-key": config["api_key"],
        "Content-Type": "application/json",
        "Accept": "audio/mpeg",
    }
    payload: Dict[str, Any] = {
        "text": tts_text,
        "model_id": config["model_id"],
        "apply_text_normalization": config["apply_text_normalization"],
        "voice_settings": {
            "stability": config["stability"],
            "similarity_boost": config["similarity_boost"],
            "style": config["style"],
            "speed": config["speed"],
            "use_speaker_boost": config["use_speaker_boost"],
        },
    }
    if config["language_code"]:
        payload["language_code"] = config["language_code"]
    if config["pronunciation_dictionary_id"]:
        locator: Dict[str, str] = {
            "pronunciation_dictionary_id": config["pronunciation_dictionary_id"]
        }
        if config["pronunciation_dictionary_version_id"]:
            locator["version_id"] = config["pronunciation_dictionary_version_id"]
        payload["pronunciation_dictionary_locators"] = [locator]

    params = {"output_format": config["output_format"]}

    try:
        import httpx
    except ImportError as exc:
        raise RuntimeError(
            "The httpx package is required to call ElevenLabs. "
            "Install it before generating audio."
        ) from exc

    try:
        response = httpx.post(
            url,
            headers=headers,
            params=params,
            json=payload,
            timeout=180.0,
        )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"ElevenLabs request failed: {exc}") from exc

    if response.status_code >= 400:
        detail = _redact((response.text or "").strip(), config["api_key"])
        raise RuntimeError(
            f"ElevenLabs TTS failed with HTTP {response.status_code}: {detail[:500]}"
        )

    output_path.write_bytes(response.content)
    character_cost = response.headers.get("character-cost")
    character_count = response.headers.get("character-count")
    if character_cost is not None or character_count is not None:
        print(
            "ElevenLabs usage: "
            f"character-cost={character_cost or 'n/a'}, "
            f"character-count={character_count or 'n/a'}"
        )
    return output_path
