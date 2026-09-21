import os
import sys
from pathlib import Path

from dotenv import load_dotenv


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.script_runtime import ScriptRuntimeQAError, format_runtime_report, require_runtime_pass
from services.voice_service import VoiceConfigError, synthesize_speech


load_dotenv(ROOT / ".env")

SCRIPT_FILE = Path(
    os.getenv(
        "VOICE_SCRIPT_FILE",
        "content/scripts/miracles_supernatural_script_hi_v3.md",
    )
)
OUTPUT_DIR = Path("content/output/audio")
OUTPUT_FILE = Path(
    os.getenv("VOICE_OUTPUT_FILE", str(OUTPUT_DIR / "miracles_supernatural_hi_v3.mp3"))
)


def generate_voice(script: str, output_file: Path) -> Path:
    return synthesize_speech(script, output_file)


if __name__ == "__main__":
    print("Voice agent started...")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if not SCRIPT_FILE.exists():
        print(f"Voice generation blocked: script not found at {SCRIPT_FILE}")
        sys.exit(1)

    script = SCRIPT_FILE.read_text(encoding="utf-8")
    if not script.strip():
        print(f"Voice generation blocked: script file is empty: {SCRIPT_FILE}")
        sys.exit(1)

    try:
        require_runtime_pass(script)
    except ScriptRuntimeQAError as exc:
        print("Voice generation blocked: script failed runtime QA.")
        print(format_runtime_report(exc.report))
        print("Actual audio generation did not run.")
        sys.exit(1)

    try:
        output_file = generate_voice(script, OUTPUT_FILE)
    except VoiceConfigError as exc:
        print("Voice generation blocked: configuration is incomplete.")
        print(str(exc))
        print("Actual audio generation did not run.")
        sys.exit(1)
    except Exception as exc:
        print("Voice generation failed.")
        print(str(exc))
        sys.exit(1)

    print("Voice generation completed.")
    print(f"Saved to: {output_file}")
