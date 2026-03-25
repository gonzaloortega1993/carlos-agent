"""
Carlos AI — Creative Brief Generator
Generates a music video brief using Claude + Gemini mood board.
Usage: python carlos_generate_brief.py
"""

import json
import os
import re
import sqlite3
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import anthropic
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
GEMINI_API_KEY    = os.getenv("GEMINI_API_KEY")
DB_PATH      = Path(__file__).parent.parent / "data" / "carlos.db"
MEMORY_PATH      = Path(__file__).parent.parent / "memory" / "carlos_marketing_memory.md"
GUIDELINES_PATH  = Path(__file__).parent.parent / "memory" / "brand_guidelines.md"
BRIEFS_DIR   = Path(__file__).parent.parent / "briefs"
BRIEFS_DIR.mkdir(exist_ok=True)


# ── DB ────────────────────────────────────────────────────────────────────────

def init_briefs_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS briefs (
            id               TEXT PRIMARY KEY,
            created_at       TEXT NOT NULL,
            topic            TEXT,
            visual_style     TEXT,
            setting          TEXT,
            mood             TEXT,
            lighting         TEXT,
            color_palette    TEXT,
            genre            TEXT,
            bpm              TEXT,
            sound_mood       TEXT,
            reference_tracks TEXT,
            collaboration    TEXT,
            collab_why       TEXT,
            hook             TEXT,
            duration         TEXT,
            shooting_style   TEXT,
            key_insight      TEXT,
            mood_board_path  TEXT,
            status           TEXT DEFAULT 'PENDING'
        )
    """)
    conn.commit()


def next_brief_id(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT COUNT(*) FROM briefs").fetchone()
    return f"brief_{(row[0] + 1):03d}"


# ── Data loading ──────────────────────────────────────────────────────────────

def load_memory() -> str:
    return MEMORY_PATH.read_text(encoding="utf-8") if MEMORY_PATH.exists() else ""


def load_brand_guidelines() -> str:
    if not GUIDELINES_PATH.exists():
        return ""
    return GUIDELINES_PATH.read_text(encoding="utf-8")


def load_top_videos(conn: sqlite3.Connection, limit: int = 15) -> str:
    # Only Shorts are organic — all long-form had paid ad budgets
    rows = conn.execute("""
        SELECT title, views, likes, comments, duration, published_date
        FROM videos
        WHERE platform = 'youtube'
          AND duration_sec <= 60
          AND (notes IS NULL OR notes != 'paid_promotion')
        ORDER BY views DESC
        LIMIT ?
    """, (limit,)).fetchall()

    if not rows:
        # duration_sec column may not exist yet — fallback to ISO duration heuristic
        rows = conn.execute("""
            SELECT title, views, likes, comments, duration, published_date
            FROM videos
            WHERE platform = 'youtube'
              AND (duration LIKE 'PT%S' OR duration LIKE 'PT_S' OR duration LIKE 'PT__S')
              AND duration NOT LIKE 'PT%M%'
              AND duration NOT LIKE 'PT%H%'
            ORDER BY views DESC
            LIMIT ?
        """, (limit,)).fetchall()

    lines = ["Top organic Shorts (≤60s, no paid budget):"]
    for i, (title, views, likes, comments, dur, dt) in enumerate(rows, 1):
        like_rate = f"{likes/max(views,1)*100:.1f}%"
        lines.append(f"  {i:2}. {views:>6,} views | {like_rate} likes | {dur} | {title[:55]}")
    return "\n".join(lines)


# ── Claude prompt ─────────────────────────────────────────────────────────────

BRIEF_PROMPT = """You are Carlos, an AI creative director for Logan Infinito's music content.
Logan Infinito is an Argentine trap/hip-hop artist based in Copenhagen, Denmark.
The channel is building its organic algorithm from scratch — all past long-form videos had paid ad budgets, so past view counts are NOT reliable organic signals.

Based on the data below, generate ONE creative brief for a new music video.

=== CRITICAL CONTEXT ===
{memory}

=== BRAND GUIDELINES (PRIMARY SOURCE — follow these strictly) ===
{brand_guidelines}

=== YOUTUBE SHORTS DATA (only reliable organic signal) ===
{top_videos}

=== RULES ===
- The Brand Book is the single most important input — every creative decision must align with it
- Do NOT suggest concepts based on "this got views before" — those were paid, not organic
- Do NOT repeat the generic "Argentine rapper in Copenhagen" angle — it is overused and not differentiated enough
- Use Darral Eves / YouTube Formula principles for hook design and retention structure
- Brief must be shootable tomorrow — specific, actionable, no vague directions
- Always suggest a collab artist
- Must NOT appear in the "Already Executed" section

=== OUTPUT FORMAT ===
Reply with EXACTLY these labeled fields (no extra headers, no markdown):

TOPIC: [one sentence — the specific story/theme of the video]

VISUAL STYLE: [cinematography approach aligned with brand book]
SETTING: [specific location(s)]
MOOD: [emotional tone aligned with brand values]
LIGHTING: [lighting style — must align with brand book: natural, no studio rigs]
COLOR PALETTE: [from brand book palette: earth tones, clay, red #a42117, black, white]

GENRE: [music genre]
BPM: [range]
SOUND MOOD: [energy and feel]
REFERENCE TRACKS: [2-3 real songs/artists as references]

COLLABORATION: [specific artist profile or name]
COLLAB WHY: [reasoning — not based on past paid video performance]

HOOK: [exactly what happens in the first 3 seconds — use Darral Eves hook principles: pattern interrupt, curiosity gap, or strong visual statement]

DURATION: [e.g. 2-3 min]
SHOOTING STYLE: [one sentence — must reflect brand book: raw, handheld, no studio]

KEY INSIGHT: [one sentence from the Brand Book that justifies this brief]"""


def generate_brief_with_claude(memory: str, top_videos: str, brand_guidelines: str = "") -> str:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    guidelines_text = brand_guidelines if brand_guidelines else "_No brand guidelines uploaded yet — using performance data only._"
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1200,
        messages=[{"role": "user", "content": BRIEF_PROMPT.format(
            memory=memory,
            top_videos=top_videos,
            brand_guidelines=guidelines_text,
        )}]
    )
    return message.content[0].text


def parse_brief(text: str) -> dict:
    fields = [
        "TOPIC", "VISUAL STYLE", "SETTING", "MOOD", "LIGHTING", "COLOR PALETTE",
        "GENRE", "BPM", "SOUND MOOD", "REFERENCE TRACKS",
        "COLLABORATION", "COLLAB WHY", "HOOK", "DURATION", "SHOOTING STYLE", "KEY INSIGHT"
    ]
    result = {}
    for i, field in enumerate(fields):
        next_fields = fields[i+1:]
        if next_fields:
            lookahead = "|".join(re.escape(f) for f in next_fields)
            pattern = rf"^{re.escape(field)}:\s*(.+?)(?=\n(?:{lookahead}):)"
        else:
            pattern = rf"^{re.escape(field)}:\s*(.+)"
        match = re.search(pattern, text, re.DOTALL | re.MULTILINE | re.IGNORECASE)
        key = field.lower().replace(" ", "_")
        result[key] = match.group(1).strip() if match else ""
    return result


# ── JSON export ──────────────────────────────────────────────────────────────

def save_brief_json(brief_id: str, p: dict, mood_board_path: str | None) -> Path:
    data = {
        "id": brief_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "PENDING",
        "topic": p.get("topic", ""),
        "aesthetic": {
            "visual_style":   p.get("visual_style", ""),
            "setting":        p.get("setting", ""),
            "mood":           p.get("mood", ""),
            "lighting":       p.get("lighting", ""),
            "color_palette":  p.get("color_palette", ""),
        },
        "sound_direction": {
            "genre":            p.get("genre", ""),
            "bpm":              p.get("bpm", ""),
            "mood":             p.get("sound_mood", ""),
            "reference_tracks": p.get("reference_tracks", ""),
        },
        "collaboration": {
            "artist": p.get("collaboration", ""),
            "why":    p.get("collab_why", ""),
        },
        "hook":    p.get("hook", ""),
        "format": {
            "duration":       p.get("duration", ""),
            "platform":       "YouTube",
            "shooting_style": p.get("shooting_style", ""),
        },
        "key_insight":    p.get("key_insight", ""),
        "mood_board_path": mood_board_path,
    }
    path = BRIEFS_DIR / f"{brief_id}.json"
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


# ── Markdown export ───────────────────────────────────────────────────────────

def save_brief_markdown(brief_id: str, p: dict, mood_board_path: str | None) -> Path:
    md = f"""# CREATIVE BRIEF #{brief_id.split("_")[1]}
*Generated: {date.today()} by Carlos AI*

---

## 📍 TOPIC
{p.get("topic", "")}

---

## 🎨 AESTHETIC
**Visual Style:** {p.get("visual_style", "")}
**Setting:** {p.get("setting", "")}
**Mood:** {p.get("mood", "")}
**Lighting:** {p.get("lighting", "")}
**Color Palette:** {p.get("color_palette", "")}

---

## 🎵 SOUND DIRECTION
**Genre:** {p.get("genre", "")}
**BPM:** {p.get("bpm", "")}
**Mood:** {p.get("sound_mood", "")}
**Reference Tracks:** {p.get("reference_tracks", "")}

---

## 🤝 COLLABORATION
**Suggested Artist:** {p.get("collaboration", "")}
**Why:** {p.get("collab_why", "")}

---

## 🎬 HOOK
{p.get("hook", "")}

---

## 📊 FORMAT
**Duration:** {p.get("duration", "")}
**Platform:** YouTube
**Style:** {p.get("shooting_style", "")}

---

## 🖼️ MOOD BOARD
{"![](" + mood_board_path + ")" if mood_board_path else "_Mood board not generated_"}

---
*Based on Carlos performance analysis showing: {p.get("key_insight", "")}*
"""
    path = BRIEFS_DIR / f"{brief_id}.md"
    path.write_text(md, encoding="utf-8")
    return path


# ── Gemini mood board ─────────────────────────────────────────────────────────

def generate_mood_board(p: dict, output_path: Path) -> bool:
    if not GEMINI_API_KEY:
        print("[Gemini] No API key — skipping")
        return False
    prompt = (
        f"Music video mood board. Topic: {p.get('topic', '')}. "
        f"Setting: {p.get('setting', '')}. "
        f"Mood: {p.get('mood', '')}. "
        f"Lighting: {p.get('lighting', '')}. "
        f"Color palette: {p.get('color_palette', '')}. "
        "Cinematic, photorealistic, high quality."
    )
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        response = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE", "TEXT"]),
        )
        for part in response.candidates[0].content.parts:
            if part.inline_data is not None:
                output_path.write_bytes(part.inline_data.data)
                print(f"[Gemini] Saved: {output_path.name} ({output_path.stat().st_size//1024} KB)")
                return True
        print("[Gemini] No image returned")
        return False
    except Exception as e:
        print(f"[Gemini] Failed: {e}")
        return False


# ── DB save ───────────────────────────────────────────────────────────────────

def save_to_db(conn: sqlite3.Connection, brief_id: str, p: dict,
               mood_board_path: str | None) -> None:
    conn.execute("""
        INSERT INTO briefs (
            id, created_at, topic, visual_style, setting, mood, lighting,
            color_palette, genre, bpm, sound_mood, reference_tracks,
            collaboration, collab_why, hook, duration, shooting_style,
            key_insight, mood_board_path, status
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'PENDING')
    """, (
        brief_id, datetime.now(timezone.utc).isoformat(),
        p.get("topic"), p.get("visual_style"), p.get("setting"),
        p.get("mood"), p.get("lighting"), p.get("color_palette"),
        p.get("genre"), p.get("bpm"), p.get("sound_mood"),
        p.get("reference_tracks"), p.get("collaboration"), p.get("collab_why"),
        p.get("hook"), p.get("duration"), p.get("shooting_style"),
        p.get("key_insight"), mood_board_path,
    ))
    conn.commit()


def print_db_entry(conn: sqlite3.Connection, brief_id: str) -> None:
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM briefs WHERE id = ?", (brief_id,)).fetchone()
    print("\n" + "="*60)
    print(f"DB ENTRY: {brief_id}")
    print("="*60)
    for key in row.keys():
        val = row[key]
        if val and len(str(val)) > 80:
            val = str(val)[:80] + "..."
        print(f"  {key:<18}: {val}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    conn = sqlite3.connect(DB_PATH)
    init_briefs_table(conn)
    brief_id = next_brief_id(conn)
    print(f"{'='*60}\nGenerating {brief_id}\n{'='*60}\n")

    print("[1/6] Loading memory, brand guidelines and top videos...")
    memory     = load_memory()
    guidelines = load_brand_guidelines()
    top_videos = load_top_videos(conn)
    if guidelines:
        print(f"  Brand guidelines loaded ({len(guidelines):,} chars)")
    else:
        print("  No brand guidelines found — upload PDFs to /brand_docs and run analyze_brand_docs.py")

    print("[2/6] Generating brief with Claude...")
    raw_text = generate_brief_with_claude(memory, top_videos, guidelines)
    print("\n--- RAW BRIEF ---")
    print(raw_text)

    print("\n[3/6] Parsing fields...")
    parsed = parse_brief(raw_text)

    print("[4/6] Generating mood board with Gemini...")
    mood_path = BRIEFS_DIR / f"{brief_id}_mood_board.png"
    has_image = generate_mood_board(parsed, mood_path)
    image_str = str(mood_path) if has_image else None

    print("[5/6] Exporting JSON + Markdown...")
    json_path = save_brief_json(brief_id, parsed, image_str)
    md_path   = save_brief_markdown(brief_id, parsed, image_str)
    print(f"  → {json_path}")
    print(f"  → {md_path}")

    print("[6/6] Saving to database...")
    save_to_db(conn, brief_id, parsed, image_str)
    print_db_entry(conn, brief_id)
    conn.close()

    print(f"\n{'='*60}")
    print(f"[WhatsApp] Carlos generated new brief: {parsed.get('topic', '')[:80]}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
