"""
Initializes the Carlos SQLite database with the videos schema.
"""

import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "carlos.db"


def init_db(db_path: Path = DB_PATH) -> None:
    db_path.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id              TEXT PRIMARY KEY,
            platform        TEXT NOT NULL CHECK(platform IN ('youtube', 'instagram')),
            title           TEXT,
            url             TEXT,
            views           INTEGER DEFAULT 0,
            likes           INTEGER DEFAULT 0,
            comments        INTEGER DEFAULT 0,
            duration        TEXT,
            published_date  TEXT,
            thumbnail_url   TEXT
        )
    """)
    conn.commit()
    conn.close()
    print(f"Database initialized at {db_path}")


if __name__ == "__main__":
    init_db()
