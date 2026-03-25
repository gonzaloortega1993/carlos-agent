"""
Carlos AI — Brand Document Analyzer
Reads PDFs from /brand_docs, extracts brand guidelines using Claude,
and saves insights to memory/brand_guidelines.md

Usage:
  python analyze_brand_docs.py              # process all PDFs in /brand_docs
  python analyze_brand_docs.py path/to.pdf  # process single file
"""

import os
import sys
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import anthropic
import fitz  # pymupdf
from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY  = os.getenv("ANTHROPIC_API_KEY")
BRAND_DOCS_DIR     = Path(__file__).parent.parent / "brand_docs"
MEMORY_DIR         = Path(__file__).parent.parent / "memory"
GUIDELINES_PATH    = MEMORY_DIR / "brand_guidelines.md"
BRAND_DOCS_DIR.mkdir(exist_ok=True)
MEMORY_DIR.mkdir(exist_ok=True)

EXTRACT_PROMPT = """You are building a creative intelligence system for Logan Infinito — an Argentine trap/hip-hop artist based in Copenhagen, Denmark. His brand universe is called "Post-Human Cult": Neo-Goth, cyberpunk, brutalist, Rick Owens aesthetic, 70% Rebel / 30% Creator archetype.

You are analyzing a document to extract EVERYTHING useful for generating better creative briefs and content strategy.

IMPORTANT RULES:
1. Even if the document is not directly about Logan Infinito, extract anything that could inform his content strategy, visual direction, YouTube growth, or audience building. Treat all reference material as potentially useful.
2. If the document is a YouTube strategy guide (e.g. by Darral Eves or similar coaches), extract the methodology, frameworks, and tactics — these are intentional reference material for Logan's channel growth strategy.
3. If the document contains lyrics, analysis, or content about artists like Ca7riel, Paco Amoroso, Bejo, or similar — extract the aesthetic, narrative, and creative patterns as reference points for Logan's own work.
4. If the document is a conversation transcript or agent chat, extract every insight, decision, direction, and piece of strategic advice given — these are direct inputs into Logan's content strategy.
5. Never say a document is irrelevant or wrong. Extract whatever is useful.

Structure your response with EXACTLY these sections:

## Visual Identity Insights
[Colors, aesthetics, visual references, cinematography approaches, editing styles — from any source]

## Brand Voice & Narrative
[Tone, language, lyrical themes, storytelling patterns, what resonates emotionally]

## Target Audience Insights
[Who watches, who engages, what they care about, platform behavior]

## YouTube & Content Strategy
[Growth tactics, algorithm insights, hook formulas, retention techniques, upload strategy, thumbnail principles — extract ALL methodology even from generic YouTube guides]

## Creative References & Inspirations
[Artists, films, aesthetics, tracks, visuals mentioned that could inform Logan's work]

## Strategic Decisions & Directions
[Any explicit decisions, priorities, goals, or directions stated — especially from conversation transcripts]

## Do's
[Things Logan should do based on this document]

## Don'ts
[Things Logan should avoid based on this document]

--- DOCUMENT: {filename} ---
{text}
"""


def extract_text_from_pdf(pdf_path: Path) -> str:
    doc = fitz.open(str(pdf_path))
    pages = []
    for page in doc:
        text = page.get_text()
        if text.strip():
            pages.append(text)
    doc.close()
    full_text = "\n\n".join(pages)
    print(f"  Extracted {len(full_text):,} chars from {len(pages)} pages")
    return full_text


def extract_text_from_txt(txt_path: Path) -> str:
    for encoding in ["utf-8", "latin-1", "cp1252"]:
        try:
            text = txt_path.read_text(encoding=encoding)
            print(f"  Extracted {len(text):,} chars")
            return text
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Could not decode {txt_path.name}")


def analyze_with_claude(text: str, filename: str) -> str:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    # Truncate if too long (Claude has context limits)
    if len(text) > 80000:
        print(f"  [!] Text too long ({len(text):,} chars) — truncating to 80K")
        text = text[:80000] + "\n\n[... document truncated ...]"

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        messages=[{
            "role": "user",
            "content": EXTRACT_PROMPT.format(filename=filename, text=text)
        }]
    )
    return message.content[0].text


def save_guidelines(doc_name: str, analysis: str) -> None:
    entry = f"""
---

### Source: {doc_name}
*Analyzed: {date.today()}*

{analysis}
"""

    if GUIDELINES_PATH.exists():
        existing = GUIDELINES_PATH.read_text(encoding="utf-8")
        # Replace existing entry for same doc, or append
        marker = f"### Source: {doc_name}"
        if marker in existing:
            # Find and replace the existing entry
            start = existing.index(marker) - 4  # include the "---\n\n"
            # Find next "---" separator or end of file
            next_sep = existing.find("\n---\n", start + 10)
            end = next_sep if next_sep != -1 else len(existing)
            updated = existing[:start] + entry + existing[end:]
        else:
            updated = existing + entry
    else:
        updated = f"# Brand Guidelines\n*Managed by Carlos AI*\n{entry}"

    GUIDELINES_PATH.write_text(updated, encoding="utf-8")
    print(f"  Saved to {GUIDELINES_PATH}")


def process_file(file_path: Path) -> None:
    suffix = file_path.suffix.lower()
    print(f"\nProcessing: {file_path.name}")

    if suffix == ".pdf":
        print("  Reading PDF...")
        text = extract_text_from_pdf(file_path)
    elif suffix == ".txt":
        print("  Reading TXT...")
        text = extract_text_from_txt(file_path)
    else:
        print(f"  [!] Unsupported format: {suffix} — skipping")
        return

    if not text.strip():
        print("  [!] No text extracted — file may be empty")
        return

    print("  Sending to Claude...")
    analysis = analyze_with_claude(text, file_path.name)

    print(f"  Analysis complete ({len(analysis):,} chars)")
    print("\n--- EXTRACTED GUIDELINES ---")
    print(analysis[:2000] + ("..." if len(analysis) > 2000 else ""))

    save_guidelines(file_path.name, analysis)


def main():
    if len(sys.argv) > 1:
        file_path = Path(sys.argv[1])
        if not file_path.exists():
            print(f"File not found: {file_path}")
            sys.exit(1)
        process_file(file_path)
    else:
        # Process all supported files in brand_docs/
        files = sorted(
            f for f in BRAND_DOCS_DIR.iterdir()
            if f.suffix.lower() in (".pdf", ".txt")
        )
        if not files:
            print(f"No supported files found in {BRAND_DOCS_DIR}")
            sys.exit(0)

        print(f"Found {len(files)} file(s) in {BRAND_DOCS_DIR}")
        for f in files:
            process_file(f)

    print(f"\nDone. Brand guidelines saved to: {GUIDELINES_PATH}")


if __name__ == "__main__":
    main()
