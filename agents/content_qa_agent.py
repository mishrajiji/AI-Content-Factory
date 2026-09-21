import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

RESEARCH_FILE = Path("content/output/miracles_supernatural_research.md")
SCRIPT_FILE = Path(
    os.getenv(
        "CONTENT_QA_SCRIPT_FILE",
        "content/scripts/miracles_supernatural_script_hi_v3.md",
    )
)
OUTPUT_DIR = Path("content/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
QA_OUTPUT_FILE = Path(
    os.getenv(
        "CONTENT_QA_OUTPUT_FILE",
        str(OUTPUT_DIR / "miracles_supernatural_qa_v3.md"),
    )
)


def review_script(research: str, script: str) -> str:
    prompt = f"""
You are the Content QA Agent for an AI content creation system.

Review the generated YouTube script against the research it was based on.
The script is meant for a Hindi voice-over written in native Devanagari script, not Roman/Latin Hindi.

Do not invent facts during QA.
Do not rewrite the entire script.
Identify specific problems and explain why they are problems.
Distinguish factual issues from stylistic suggestions.
Do not treat lack of evidence as proof that a claim is false.
Extraordinary claims should be clearly identified as claims unless reliable evidence establishes them.
Preserve the intended curious, scientific, and conversational tone.

Check for:
1. Factual accuracy against the provided research
2. Claims that are not supported by the research
3. Possible hallucinations or invented details (names, studies, numbers, examples, dates not in the research)
4. Whether the script incorrectly presents a claim as an established fact
5. Contradictions between research and script
6. Important missing context that could materially mislead the viewer
7. Unnecessary English words, and any Roman/Latin Hindi (the spoken script must be Devanagari; common technical terms may stay in natural Hinglish but should be written in Devanagari when that is clearer for TTS)
8. Difficult, highly formal, or unnatural Hindi
9. Repetition and weak narration
10. Sensational or misleading framing
11. Religious, community, or individual targeting or mocking
12. Whether the script is suitable for a YouTube voice-over

Overall status rules:
- PASS only if there are no critical factual, misleading, targeting, or production-blocking issues.
- NEEDS_REVISION if any critical issue exists that could make the content factually misleading or materially problematic.

Write the QA report in English, using exactly this structure:

# Overall Status

PASS / NEEDS_REVISION

# Critical Issues

List only issues that could make the content factually misleading or materially problematic.
If none, write "None."

# Factual Verification

For each important claim in the script:
- Claim
- Supported by research: YES / NO / PARTIAL
- Explanation

# Language & Narration Issues

List unnecessary English, difficult Hindi, awkward sentences, repetition, and voice-over problems.
If none, write "None."

# Sensationalism / Framing Issues

List anything that could unnecessarily exaggerate or misrepresent the subject.
If none, write "None."

# Suggested Corrections

Give concise corrections for each issue. Do not rewrite the full script.

# Final Assessment

Briefly explain whether the script is ready for the next production stage (voice/video).

RESEARCH:
----------------
{research}
----------------

SCRIPT:
----------------
{script}
----------------
"""

    response = client.responses.create(
        model="gpt-5.6-luna",
        input=prompt
    )

    return response.output_text


if __name__ == "__main__":
    print("Content QA agent started...")

    research = RESEARCH_FILE.read_text(encoding="utf-8")
    script = SCRIPT_FILE.read_text(encoding="utf-8")

    report = review_script(research, script)

    output_file = QA_OUTPUT_FILE
    output_file.write_text(report, encoding="utf-8")

    print("Content QA completed.")
    print(f"Saved to: {output_file}")
