import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

OUTPUT_DIR = Path("content/output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def research_topic(topic: str) -> str:
    prompt = f"""
You are a research agent for an AI content creation system.

Research the following topic:

{topic}

Provide:

1. Key factual information
2. Scientific or historical evidence where relevant
3. Important opposing viewpoints
4. Claims that require verification
5. Interesting angles for a YouTube video

Do not invent facts.

Clearly distinguish between:
- Established facts
- Claims
- Interpretations
- Uncertainty
"""

    response = client.responses.create(
        model="gpt-5.6-luna",
        input=prompt
    )

    return response.output_text


if __name__ == "__main__":
    topic = "Why do people believe in miracles and supernatural events?"

    print("Research agent started...")

    research = research_topic(topic)

    output_file = OUTPUT_DIR / "miracles_supernatural_research.md"
    output_file.write_text(research, encoding="utf-8")

    print("Research completed.")
    print(f"Saved to: {output_file}")