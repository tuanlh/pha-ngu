"""Score blind A/B xưng hô grades against key.json."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

DEFAULT_EVAL_DIR = Path("C:/Users/ad/Code/thuyetminh-video-trung-quoc/work/qa-vision/eval-v2")
WEIGHTS = {"heavy": 10, "medium": 5, "light": 1}


def main(eval_dir=DEFAULT_EVAL_DIR, arm_a="base", arm_b="v2"):
    eval_dir = Path(eval_dir)
    key = {item["id"]: item for item in json.loads((eval_dir / "key.json").read_text(encoding="utf-8"))}
    grades = json.loads((eval_dir / "grades.json").read_text(encoding="utf-8"))

    by_film = defaultdict(lambda: {
        "total": 0, f"{arm_b}_better": 0, f"{arm_a}_better": 0, "tie": 0, "both_wrong": 0,
        f"{arm_b}_penalty": 0, f"{arm_a}_penalty": 0, f"{arm_b}_heavy": 0, f"{arm_a}_heavy": 0,
    })

    details = []
    for g in grades:
        item = key[g["id"]]
        film = item["film"]
        st = by_film[film]
        st["total"] += 1
        w = g["winner"]
        sev = g.get("severity", "light")
        wt = WEIGHTS.get(sev, 1)
        if w == "=":
            st["tie"] += 1
            res = "="
        elif w == "both_wrong":
            st["both_wrong"] += 1
            st[f"{arm_b}_penalty"] += wt
            st[f"{arm_a}_penalty"] += wt
            if sev == "heavy":
                st[f"{arm_b}_heavy"] += 1
                st[f"{arm_a}_heavy"] += 1
            res = "both_wrong"
        elif w in ("A", "B"):
            win_arm = item[f"{w}_arm"]
            lose_arm = arm_a if win_arm == arm_b else arm_b
            st[f"{win_arm}_better"] += 1
            st[f"{lose_arm}_penalty"] += wt
            if sev == "heavy":
                st[f"{lose_arm}_heavy"] += 1
            res = win_arm
        else:
            raise ValueError(f"Unknown winner {w!r}")
        details.append({
            "id": g["id"], "film": film, "winner": res, "severity": sev, "reason": g.get("reason", ""),
            f"{arm_a}_vi": item.get(f"{arm_a}_1_vi", ""), f"{arm_b}_vi": item.get(f"{arm_b}_1_vi", ""),
            f"{arm_a}_sp": item.get(f"{arm_a}_1_sp", ""), f"{arm_b}_sp": item.get(f"{arm_b}_1_sp", ""),
            f"{arm_a}_seen": item.get(f"{arm_a}_1_seen", ""), f"{arm_b}_seen": item.get(f"{arm_b}_1_seen", ""),
        })

    tot = {k: sum(by_film[f][k] for f in by_film) for k in next(iter(by_film.values()))}
    print(f"{'Film':6s} {'N':>3s} {arm_b+'+':>5s} {arm_a+'+':>5s} {'=':>3s} {'bothX':>5s} {arm_a+'Pen':>7s} {arm_b+'Pen':>7s} {arm_a+'H':>5s} {arm_b+'H':>5s}")
    for film in sorted(by_film):
        s = by_film[film]
        print(f"{film:6s} {s['total']:3d} {s[f'{arm_b}_better']:5d} {s[f'{arm_a}_better']:5d} {s['tie']:3d} {s['both_wrong']:5d} "
              f"{s[f'{arm_a}_penalty']:7d} {s[f'{arm_b}_penalty']:7d} {s[f'{arm_a}_heavy']:5d} {s[f'{arm_b}_heavy']:5d}")
    print(f"{'TOTAL':6s} {tot['total']:3d} {tot[f'{arm_b}_better']:5d} {tot[f'{arm_a}_better']:5d} {tot['tie']:3d} {tot['both_wrong']:5d} "
          f"{tot[f'{arm_a}_penalty']:7d} {tot[f'{arm_b}_penalty']:7d} {tot[f'{arm_a}_heavy']:5d} {tot[f'{arm_b}_heavy']:5d}")

    (eval_dir / "scored.json").write_text(json.dumps({"summary": dict(by_film), "total": tot, "details": details},
                                                    ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval-dir", default=str(DEFAULT_EVAL_DIR))
    ap.add_argument("--arm-a", default="base")
    ap.add_argument("--arm-b", default="v2")
    args = ap.parse_args()
    main(args.eval_dir, args.arm_a, args.arm_b)
