import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

RESEARCH_FILE = Path("content/output/miracles_supernatural_research.md")
OUTPUT_DIR = Path("content/scripts")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_FILE = Path(
    os.getenv(
        "SCRIPT_OUTPUT_FILE",
        str(OUTPUT_DIR / "miracles_supernatural_script_hi_v3.md"),
    )
)


def create_script(research: str) -> str:
    prompt = f"""
You are a professional YouTube scriptwriter for an Indian audience.

Create a YouTube video script based ONLY on the research provided below.
Do not invent facts, names, studies, numbers, or examples that are not in the research.

LANGUAGE:
- Primary language: simple, natural spoken Hindi, written in native Devanagari script for voice-over.
- Do NOT write the spoken script in Roman/Latin Hindi. Devanagari is required.
- Write like a knowledgeable Indian person speaking to an audience, not like a textbook and not like a literary essay.
- Avoid unnecessary English words. Prefer a common spoken Hindi word when it sounds natural.
- Common technical terms may stay in natural English/Hinglish form where that is how people actually speak, but write those terms in Devanagari when that produces better TTS pronunciation.
  Example: साइकोलॉजी, सबूत, एक्सपेरिमेंट, मेडिटेशन.
- Keep well-known study names and acronyms recognizable (for example STEP). Place names and technical phrases should be written in Devanagari when Hindi TTS would misread the Latin spelling.
- Do NOT force English words or English clauses into Hindi sentences.
  Bad: "Himalaya ki freezing cold mein..."
  Bad: "हिमालय की फ्रीजिंग कोल्ड में..."
  Better: "हिमालय की कड़कड़ाती ठंड में कोई आदमी बिना गरम कपड़ों के ध्यान लगा रहा हो।"
  Bad: "serious illness अचानक ठीक हो जाती है"
  Better: "कोई भारी बीमारी अचानक ठीक हो जाती है"
  Bad: "Most miracle reports इन स्टैंडर्ड्स को completely meet नहीं करते"
  Better: "ज्यादातर चमत्कार के दावे इन मापदंडों पर पूरी तरह खरी नहीं उतरते"
- Avoid difficult, highly formal, or literary Hindi. Prefer everyday spoken words over textbook Hindi.
- Avoid Hinglish filler like "हाइली सेंसिटिव होता है", "strengthen कर सकती है" when a simple Hindi phrasing exists.
- Keep a few natural technical terms; do not translate every technical idea into heavy Sanskritized Hindi.
- Output the full voice-over script in Devanagari Hindi only. No Roman Hindi.

CONTENT PRINCIPLES:
- Never invent facts.
- Do not present an extraordinary claim as established fact without evidence.
- Clearly distinguish facts, claims, interpretations, and uncertainty.
- Do not attack or mock any religion, community, or individual.
- Maintain a curious, skeptical, and evidence-based tone.
- Explain the psychology and science behind extraordinary claims. Do not simply dismiss them.

SCRIPT STYLE:
- Strong curiosity-driven opening.
- Cinematic but conversational.
- Short paragraphs suitable for voice-over. One thought per short paragraph. Prefer 1-2 sentences, then a line break.
- Natural transitions. Avoid repeating the same explanation.
- End with a thought-provoking close, not a forced or preachy conclusion.

STRUCTURE:
1. Strong opening hook
2. Introduce the mystery/question
3. Explain the scientific evidence
4. Explain the psychology behind belief
5. Discuss evidence vs extraordinary claims
6. End with a thought-provoking conclusion

TARGET LENGTH:
Approximately 6 minutes of spoken Hindi narration.
Aim for about 850–950 words (~140 spoken words per minute).
Do not write a longer essay and expect faster TTS to compensate.

RESEARCH:
----------------
{research}
----------------
"""

    response = client.responses.create(
        model="gpt-5.6-luna",
        input=prompt
    )

    return response.output_text


if __name__ == "__main__":
    print("Script agent started...")

    research = RESEARCH_FILE.read_text(encoding="utf-8")

    script = create_script(research)

    output_file = OUTPUT_FILE
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(script, encoding="utf-8")

    print("Script completed.")
    print(f"Saved to: {output_file}")