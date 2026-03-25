"""
Analyzes a reference YouTube video using YouTube API + Claude.
Usage: python analyze_reference_video.py <youtube_url>
"""

import os
import re
import sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from datetime import date
from pathlib import Path

import anthropic
from dotenv import load_dotenv
from googleapiclient.discovery import build

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
MEMORY_PATH = Path(__file__).parent.parent / "memory" / "carlos_marketing_memory.md"


def extract_video_id(url: str) -> str:
    patterns = [
        r"(?:v=)([a-zA-Z0-9_-]{11})",
        r"(?:youtu\.be/)([a-zA-Z0-9_-]{11})",
        r"(?:shorts/)([a-zA-Z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    raise ValueError(f"Could not extract video ID from URL: {url}")


def fetch_video_data(video_id: str) -> dict:
    youtube = build("youtube", "v3", developerKey=YOUTUBE_API_KEY)
    response = youtube.videos().list(
        part="snippet,statistics,contentDetails",
        id=video_id
    ).execute()

    if not response.get("items"):
        raise ValueError(f"Video not found: {video_id}")

    item = response["items"][0]
    stats = item.get("statistics", {})
    snippet = item["snippet"]

    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "title": snippet["title"],
        "description": snippet.get("description", "")[:500],
        "published_at": snippet["publishedAt"][:10],
        "duration": item["contentDetails"]["duration"],
        "view_count": int(stats.get("viewCount", 0)),
        "like_count": int(stats.get("likeCount", 0)),
        "comment_count": int(stats.get("commentCount", 0)),
        "tags": snippet.get("tags", []),
        "channel_title": snippet.get("channelTitle", ""),
    }


def analyze_with_claude(video: dict) -> str:
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    prompt = f"""Analyze this viral hip-hop/trap video. Based on the title, stats, and what you can infer:

Video: {video['title']}
Channel: {video['channel_title']}
URL: {video['url']}
Published: {video['published_at']}
Duration: {video['duration']}
Views: {video['view_count']:,}
Likes: {video['like_count']:,}
Comments: {video['comment_count']:,}
Like rate: {video['like_count']/max(video['view_count'],1)*100:.2f}%
Tags: {', '.join(video['tags'][:10]) if video['tags'] else 'none'}
Description snippet: {video['description'][:200] if video['description'] else 'none'}

Answer these questions:
- What topic/theme does it cover?
- What aesthetic/vibe does the title suggest?
- Why do you think it went viral?
- What can we learn for Logan Infinito's future content?"""

    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )
    return message.content[0].text


def append_to_memory(video: dict, analysis: str) -> None:
    existing = MEMORY_PATH.read_text(encoding="utf-8")

    entry = f"""
### [{video['title'][:60]}]({video['url']})
*Analyzed: {date.today()} | {video['view_count']:,} views | {video['like_count']:,} likes | {video['published_at']}*

{analysis}

---
"""

    if "## Reference Analysis" in existing:
        # Append after the section header
        insert_at = existing.index("## Reference Analysis") + len("## Reference Analysis")
        updated = existing[:insert_at] + "\n" + entry + existing[insert_at:]
    else:
        updated = existing + f"\n\n## Reference Analysis\n{entry}"

    MEMORY_PATH.write_text(updated, encoding="utf-8")
    print(f"Analysis appended to {MEMORY_PATH}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python analyze_reference_video.py <youtube_url>")
        sys.exit(1)

    url = sys.argv[1]

    print(f"Extracting video ID from: {url}")
    video_id = extract_video_id(url)
    print(f"Video ID: {video_id}")

    print("Fetching video data from YouTube API...")
    video = fetch_video_data(video_id)
    print(f"Title: {video['title']}")
    print(f"Views: {video['view_count']:,} | Likes: {video['like_count']:,}")

    print("\nSending to Claude for analysis...")
    analysis = analyze_with_claude(video)
    print("\n--- CLAUDE'S ANALYSIS ---")
    print(analysis)

    append_to_memory(video, analysis)


if __name__ == "__main__":
    main()
