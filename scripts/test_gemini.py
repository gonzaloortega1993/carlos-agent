"""
Test Gemini image generation for Carlos mood boards.
Uses google-genai SDK (Imagen via Gemini).
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import ClientError

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
BRIEFS_DIR = Path(__file__).parent.parent / "briefs"
BRIEFS_DIR.mkdir(exist_ok=True)


def generate_mood_board(prompt: str, output_path: Path) -> Path:
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not set in .env")

    client = genai.Client(api_key=GEMINI_API_KEY)

    print(f"Generating mood board...")
    print(f"Prompt: {prompt}")

    response = client.models.generate_content(
        model="gemini-2.5-flash-image",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
        ),
    )

    for part in response.candidates[0].content.parts:
        if part.inline_data is not None:
            output_path.write_bytes(part.inline_data.data)
            print(f"Saved to {output_path}")
            return output_path

    raise RuntimeError("No image returned in response")


if __name__ == "__main__":
    prompt = (
        "Hip-hop music video, street aesthetic, Buenos Aires urban setting, "
        "sunset lighting, vibrant colors"
    )
    output = BRIEFS_DIR / "test_mood_board.png"
    try:
        generate_mood_board(prompt, output)
        size_kb = output.stat().st_size // 1024
        print(f"Image size: {size_kb} KB")
    except ClientError as e:
        if "RESOURCE_EXHAUSTED" in str(e) or "quota" in str(e).lower():
            print("\n[BILLING REQUIRED]")
            print("Gemini image generation requires a paid Google AI plan.")
            print("Enable billing at: https://ai.dev/projects")
            print("All image models (Imagen 4, gemini-*-image) have free tier quota = 0.")
        elif "Imagen 3 is only available on paid plans" in str(e):
            print("\n[BILLING REQUIRED] Imagen requires a paid Google AI plan.")
        else:
            raise
