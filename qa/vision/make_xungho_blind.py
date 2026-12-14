"""Build a blind A/B xưng hô evaluation package from completed T093 Vision runs."""
import argparse
import json
from pathlib import Path
import random
import re

MAIN_WORK = Path("C:/Users/ad/Code/thuyetminh-video-trung-quoc/work")
RUNS_DIR = MAIN_WORK / "qa-vision" / "runs"

FILMS = ["22496", "17992", "21052", "4588"]

# Lexicon of Vietnamese pronouns, kinship terms, and rank/title address forms (case-insensitive whole-phrase match).
PRONOUNS = [
    "ta", "ngươi", "tôi", "mình", "cậu", "tớ", "thuộc hạ", "tại hạ", "hạ quan", "mạt tướng", "ti chức",
    "tiểu nhân", "thảo dân", "bổn tọa", "bổn quan", "bổn vương", "bổn cô nương", "lão phu", "lão nương",
    "lão tử", "trẫm", "thần", "vi thần", "bệ hạ", "hoàng thượng", "nương nương", "điện hạ", "vương gia",
    "tướng quân", "đường chủ", "tông chủ", "chưởng môn", "trưởng lão", "sư phụ", "sư tôn", "đồ nhi", "đệ tử",
    "sư huynh", "sư tỷ", "sư đệ", "sư muội", "huynh", "đệ", "ca", "ca ca", "tỷ", "tỷ tỷ", "muội", "muội muội",
    "con", "cháu", "cha", "phụ thân", "mẹ", "mẫu thân", "thúc", "bá", "thẩm", "cô", "dì", "ông", "bà",
    "lão gia", "phu nhân", "thiếu gia", "tiểu thư", "cô nương", "công tử", "công chúa", "chủ nhân", "ân công",
    "tiền bối", "vãn bối", "đạo hữu", "các hạ", "ngài", "người", "hắn", "y", "nàng", "nó", "chúng ta",
    "bọn ta", "các ngươi",
]
PRONOUN_RE = re.compile(
    r"(?<!\w)(" + "|".join(re.escape(p) for p in sorted(PRONOUNS, key=len, reverse=True)) + r")(?!\w)",
    re.I,
)


def extract_pronouns(text):
    return frozenset(m.group(1).lower() for m in PRONOUN_RE.finditer(text or ""))


def frame_name(line):
    return f"{(line['start_ms'] + line['end_ms']) // 2:09d}.jpg"


def format_time(ms):
    s = ms // 1000
    return f"{s // 60:02d}:{s % 60:02d}"


def build(arm_a="base", arm_b="v2", out_dir=None):
    out_dir = Path(out_dir) if out_dir else (MAIN_WORK / "qa-vision" / "eval-v2")
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(20261214)
    tier1_total = 0

    per_film = {}
    for film in FILMS:
        data = {}
        for run in (f"{arm_a}-1", f"{arm_a}-2", f"{arm_b}-1", f"{arm_b}-2"):
            data[run] = json.loads((RUNS_DIR / film / run / "translation.json").read_text(encoding="utf-8"))
        bible = json.loads((RUNS_DIR / film / f"{arm_a}-1" / "translation.json.final-bible.json").read_text(encoding="utf-8"))["bible"]

        tier1, tier2 = [], []
        for i in range(len(data[f"{arm_a}-1"])):
            p_a1 = extract_pronouns(data[f"{arm_a}-1"][i]["vi"])
            p_a2 = extract_pronouns(data[f"{arm_a}-2"][i]["vi"])
            p_b1 = extract_pronouns(data[f"{arm_b}-1"][i]["vi"])
            p_b2 = extract_pronouns(data[f"{arm_b}-2"][i]["vi"])
            if p_a1 == p_a2 and p_b1 == p_b2 and p_a1 != p_b1:
                tier1.append((i, 1))
            elif p_b1 == p_b2 and p_b1 != p_a1 and p_b1 != p_a2:
                tier2.append((i, 2))
        tier1_total += len(tier1)
        per_film[film] = (data, bible, tier1, tier2)

    use_tier2 = tier1_total < 30
    print(f"Tier 1 ({arm_a} vs {arm_b}): {tier1_total} items; use_tier2={use_tier2}")

    key_records = []
    for film in FILMS:
        data, bible, tier1, tier2 = per_film[film]
        selected = tier1 + (tier2 if use_tier2 else [])
        print(f"  {film}: tier1={len(tier1)}, tier2={len(tier2)}, selected={len(selected)}")

        lines_out = [
            f"# Blind Xưng Hô Evaluation — Film {film}",
            "",
            "## Film Bible",
            f"- **Summary**: {bible.get('summary') or '(none)'}",
            "- **Characters**:",
        ]
        for c in bible.get("characters") or []:
            aliases = ", ".join(str(a) for a in c.get("aliases") or [] if a)
            al_txt = f" (aliases: {aliases})" if aliases else ""
            lines_out.append(f"  - {c.get('zh', '')} -> {c.get('vi', '')} [{c.get('gender', '?')}; {c.get('role', '')}]{al_txt}")
        lines_out.append("- **Address pairs**:")
        for p in bible.get("address") or []:
            lines_out.append(f"  - {p.get('from', '')} -> {p.get('to', '')}: self={p.get('self', '')}, other={p.get('other', '')} ({p.get('note', '')})")
        lines_out.extend(["", "## Items", ""])

        frames_root = MAIN_WORK / "qa-vision" / film / "frames"
        for idx, tier in selected:
            a1_vi = data[f"{arm_a}-1"][idx]["vi"]
            b1_vi = data[f"{arm_b}-1"][idx]["vi"]
            b_is_a = rng.choice([True, False])
            shown_a, shown_b = (b1_vi, a1_vi) if b_is_a else (a1_vi, b1_vi)
            item_id = f"{film}-L{idx + 1}"
            key_records.append({
                "id": item_id,
                "film": film,
                "line": idx + 1,
                "tier": tier,
                "A_arm": arm_b if b_is_a else arm_a,
                "B_arm": arm_a if b_is_a else arm_b,
                f"{arm_a}_1_vi": a1_vi,
                f"{arm_a}_2_vi": data[f"{arm_a}-2"][idx]["vi"],
                f"{arm_b}_1_vi": b1_vi,
                f"{arm_b}_2_vi": data[f"{arm_b}-2"][idx]["vi"],
                f"{arm_a}_1_sp": data[f"{arm_a}-1"][idx].get("speaker_guess", ""),
                f"{arm_b}_1_sp": data[f"{arm_b}-1"][idx].get("speaker_guess", ""),
                f"{arm_a}_1_seen": data[f"{arm_a}-1"][idx].get("speaker_seen", ""),
                f"{arm_b}_1_seen": data[f"{arm_b}-1"][idx].get("speaker_seen", ""),
            })
            row = data[f"{arm_a}-1"][idx]
            frame_p = frames_root / frame_name(row)
            lines_out.append(f"### {item_id} (Tier {tier}, {format_time(row['start_ms'])}, [{row.get('gender', '?')}])")
            lines_out.append(f"- **Frame**: `{frame_p.as_posix()}`")
            lines_out.append("- **Chinese context (±4 lines)**:")
            for k in range(max(0, idx - 4), min(len(data[f"{arm_a}-1"]), idx + 5)):
                r_k = data[f"{arm_a}-1"][k]
                zh = r_k.get("zh_corrected") or r_k["zh"]
                marker = ">>> " if k == idx else "    "
                lines_out.append(f"  {marker}L{k + 1} [{r_k.get('gender', '?')}]: {zh}")
            lines_out.append(f"- **A**: {shown_a}")
            lines_out.append(f"- **B**: {shown_b}")
            lines_out.append("")

        (out_dir / f"blind-{film}.md").write_text("\n".join(lines_out), encoding="utf-8")

    (out_dir / "key.json").write_text(json.dumps(key_records, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {len(key_records)} blind items to {out_dir}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm-a", default="base")
    ap.add_argument("--arm-b", default="v2")
    ap.add_argument("--out-dir", default=None)
    args = ap.parse_args()
    build(args.arm_a, args.arm_b, args.out_dir)
