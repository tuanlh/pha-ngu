"""Build backend/data/hanviet.json from the MIT hanviet-pinyin-wordlist CSV.

Source: https://github.com/ph0ngp/hanviet-pinyin-wordlist (hanviet.csv, MIT, (c) 2024 Phong Phan).
The CSV is keyed by traditional characters and Mandarin pinyin with tone digits; "*" means every
pronunciation shares the same Sino-Vietnamese readings. Simplified forms are added through OpenCC so
the runtime needs no conversion.

Usage: python qa/build_hanviet.py hanviet.csv backend/data/hanviet.json
"""
import ast
import csv
import json
import sys
from pathlib import Path


def build(csv_path):
    from opencc import OpenCC

    t2s = OpenCC("t2s")
    table = {}
    with open(csv_path, encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            char, pinyin = row["char"].strip(), row["pinyin"].strip()
            readings = [r.strip() for r in ast.literal_eval(row["hanviet"]) if r.strip()]
            if len(char) != 1 or not readings:
                continue
            for key in dict.fromkeys((char, t2s.convert(char))):
                slot = table.setdefault(key, {})
                merged = slot.setdefault(pinyin, [])
                for reading in readings:
                    if reading not in merged:
                        merged.append(reading)
    return dict(sorted(table.items()))


if __name__ == "__main__":
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    data = build(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(data)} characters -> {target}")
