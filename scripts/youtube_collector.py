"""
YouTube Data API v3 collector for Carlos agent.
Fetches channel info and video performance metrics.
"""

import os
import json
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

load_dotenv()

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY")
YOUTUBE_CHANNEL_ID = os.getenv("YOUTUBE_CHANNEL_ID")
DATA_DIR = Path(__file__).parent.parent / "data"
DATA_DIR.mkdir(exist_ok=True)


def get_youtube_client():
    if not YOUTUBE_API_KEY:
        raise ValueError("YOUTUBE_API_KEY not set in .env")
    return build("youtube", "v3", developerKey=YOUTUBE_API_KEY)


def get_channel_info(youtube, channel_id: str) -> dict:
    response = youtube.channels().list(
        part="snippet,statistics,contentDetails",
        id=channel_id
    ).execute()

    if not response.get("items"):
        raise ValueError(f"Channel not found: {channel_id}")

    channel = response["items"][0]
    return {
        "channel_id": channel["id"],
        "title": channel["snippet"]["title"],
        "description": channel["snippet"].get("description", ""),
        "subscriber_count": int(channel["statistics"].get("subscriberCount", 0)),
        "video_count": int(channel["statistics"].get("videoCount", 0)),
        "view_count": int(channel["statistics"].get("viewCount", 0)),
        "uploads_playlist_id": channel["contentDetails"]["relatedPlaylists"]["uploads"],
    }


def get_video_ids_from_playlist(youtube, playlist_id: str, max_results: int = 50) -> list[str]:
    video_ids = []
    next_page_token = None

    while len(video_ids) < max_results:
        response = youtube.playlistItems().list(
            part="contentDetails",
            playlistId=playlist_id,
            maxResults=min(50, max_results - len(video_ids)),
            pageToken=next_page_token
        ).execute()

        for item in response["items"]:
            video_ids.append(item["contentDetails"]["videoId"])

        next_page_token = response.get("nextPageToken")
        if not next_page_token:
            break

    return video_ids


def get_video_details(youtube, video_ids: list[str]) -> list[dict]:
    videos = []

    # API allows max 50 IDs per request
    for i in range(0, len(video_ids), 50):
        batch = video_ids[i:i + 50]
        response = youtube.videos().list(
            part="snippet,statistics,contentDetails",
            id=",".join(batch)
        ).execute()

        for item in response.get("items", []):
            stats = item.get("statistics", {})
            snippet = item["snippet"]
            videos.append({
                "video_id": item["id"],
                "title": snippet["title"],
                "description": snippet.get("description", ""),
                "published_at": snippet["publishedAt"],
                "tags": snippet.get("tags", []),
                "category_id": snippet.get("categoryId", ""),
                "duration": item["contentDetails"]["duration"],
                "view_count": int(stats.get("viewCount", 0)),
                "like_count": int(stats.get("likeCount", 0)),
                "comment_count": int(stats.get("commentCount", 0)),
                "thumbnail_url": snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
            })

    return videos


def collect_channel_data(channel_id: str = None, max_videos: int = 500) -> dict:
    channel_id = channel_id or YOUTUBE_CHANNEL_ID
    if not channel_id:
        raise ValueError("YOUTUBE_CHANNEL_ID not set in .env")

    youtube = get_youtube_client()

    print(f"Fetching channel info for: {channel_id}")
    channel_info = get_channel_info(youtube, channel_id)
    print(f"Channel: {channel_info['title']} ({channel_info['subscriber_count']:,} subscribers)")

    print(f"Fetching up to {max_videos} video IDs...")
    video_ids = get_video_ids_from_playlist(
        youtube, channel_info["uploads_playlist_id"], max_results=max_videos
    )
    print(f"Found {len(video_ids)} videos")

    print("Fetching video details...")
    videos = get_video_details(youtube, video_ids)

    result = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "channel": channel_info,
        "videos": videos,
    }

    output_path = DATA_DIR / f"youtube_{channel_id}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"Saved to {output_path}")

    return result


if __name__ == "__main__":
    try:
        data = collect_channel_data()
        print(f"\nTop 5 videos by views:")
        top = sorted(data["videos"], key=lambda v: v["view_count"], reverse=True)[:5]
        for i, v in enumerate(top, 1):
            title = v['title'].encode('ascii', errors='replace').decode('ascii')
            print(f"  {i}. {title} — {v['view_count']:,} views")
    except HttpError as e:
        print(f"YouTube API error: {e}")
    except ValueError as e:
        print(f"Config error: {e}")
