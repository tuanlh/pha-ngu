"""Build backend/data/vietphrase.json.gz from a community VietPhrase.txt.

Source: https://github.com/truyencuatui/VietPhrase (VietPhrase.txt, UTF-16, "中文=nghĩa 1/nghĩa 2").
The community convert data has no stated license; the project owner accepted that risk.
Only 2-6 character Han entries are kept, each with its first rendering of at most five words.

Usage: python qa/build_vietphrase.py VietPhrase.txt backend/data/vietphrase.json.gz
"""
import gzip
import json
import re
import sys
from pathlib import Path

HAN_WORD = re.compile(r"^[㐀-鿿]{2,6}$")
HAN = re.compile(r"[㐀-鿿]")


def build(source):
    raw = Path(source).read_bytes()
    text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8-sig")
    table = {}
    for line in text.splitlines():
        if "=" not in line:
            continue
        zh, vi = line.split("=", 1)
        zh = zh.strip()
        first = vi.split("/")[0].strip()
        if not HAN_WORD.match(zh) or zh in table or not first or HAN.search(first) or len(first.split()) > 5:
            continue
        table[zh] = first
    return table


def main():
    source, output = sys.argv[1], Path(sys.argv[2])
    table = build(source)
    data = json.dumps(dict(sorted(table.items())), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    output.write_bytes(gzip.compress(data, mtime=0))
    print(f"{len(table)} entries, {output.stat().st_size} bytes")


if __name__ == "__main__":
    main()
