"""Script Length / Runtime QA gate. Local only — no OpenAI or ElevenLabs calls."""

from __future__ import annotations

import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from services.script_runtime import evaluate_script_runtime, format_runtime_report


SCRIPT_FILE = Path(
    os.getenv(
        "RUNTIME_QA_SCRIPT_FILE",
        "content/scripts/miracles_supernatural_script_hi_v3.md",
    )
)
OUTPUT_DIR = Path("content/output")
OUTPUT_FILE = Path(
    os.getenv(
        "RUNTIME_QA_OUTPUT_FILE",
        str(OUTPUT_DIR / "miracles_supernatural_runtime_qa_v3.md"),
    )
)


def review_script_runtime(script: str) -> str:
    report = evaluate_script_runtime(script)
    return format_runtime_report(report)


if __name__ == "__main__":
    print("Script runtime QA agent started...")

    if not SCRIPT_FILE.exists():
        print(f"Runtime QA blocked: script not found at {SCRIPT_FILE}")
        sys.exit(1)

    script = SCRIPT_FILE.read_text(encoding="utf-8")
    report = evaluate_script_runtime(script)
    markdown = format_runtime_report(report)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_FILE.write_text(markdown, encoding="utf-8")

    print(markdown)
    print(f"Saved to: {OUTPUT_FILE}")

    if not report.passed:
        sys.exit(1)
