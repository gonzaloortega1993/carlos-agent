"""
Loads YouTube JSON data into the Carlos SQLite database using pandas.
"""

import json
import sqlite3
from pathlib import Path

import pandas as pd

from init_db import DB_PATH, init_db

DATA_DIR = Path(__file__).parent.parent / "data"


def youtube_json_to_df(json_path: Path) -> pd.DataFrame:
    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    for v in data["videos"]:
        rows.append({
            "id":             f"yt_{v['video_id']}",
            "platform":       "youtube",
            "title":          v["title"],
            "url":            f"https://www.youtube.com/watch?v={v['video_id']}",
            "views":          v["view_count"],
            "likes":          v["like_count"],
            "comments":       v["comment_count"],
            "duration":       v["duration"],
            "published_date": v["published_at"][:10],
            "thumbnail_url":  v["thumbnail_url"],
        })

    return pd.DataFrame(rows)


def save_to_db(json_path: Path, db_path: Path = DB_PATH) -> int:
    init_db(db_path)
    df = youtube_json_to_df(json_path)

    conn = sqlite3.connect(db_path)
    df.to_sql("videos", conn, if_exists="replace", index=False)
    conn.close()

    print(f"Saved {len(df)} videos to {db_path}")
    return len(df)


def find_latest_youtube_json() -> Path:
    files = sorted(DATA_DIR.glob("youtube_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        raise FileNotFoundError("No YouTube JSON files found in data/")
    return files[0]


if __name__ == "__main__":
    json_path = find_latest_youtube_json()
    print(f"Loading: {json_path.name}")
    save_to_db(json_path)
