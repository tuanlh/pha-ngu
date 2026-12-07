"""Community VietPhrase lookup for genre terms (筑基 → Trúc Cơ, 灵根 → Linh căn).

The table sits below the user, series, Bible and profile layers: it only fills a glossary term that
none of them rendered. It is optional: without data/vietphrase.json.gz every lookup returns "".
"""
import gzip
import json
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "vietphrase.json.gz"


@lru_cache(maxsize=1)
def table():
    if not DATA.is_file():
        return {}
    try:
        return json.loads(gzip.decompress(DATA.read_bytes()).decode("utf-8"))
    except (OSError, ValueError):
        return {}


def lookup(zh):
    """The first VietPhrase rendering of a 2-6 character Han word, or ""."""
    return table().get((zh or "").strip(), "")
