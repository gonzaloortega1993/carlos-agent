"""
Loads Carlos marketing memory as a string for Claude context injection.
"""

from pathlib import Path

MEMORY_PATH = Path(__file__).parent.parent / "memory" / "carlos_marketing_memory.md"


def load_memory(path: Path = MEMORY_PATH) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


if __name__ == "__main__":
    print(load_memory())
