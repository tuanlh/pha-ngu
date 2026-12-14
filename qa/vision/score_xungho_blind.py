"""Score blind A/B xưng hô grades against work/qa-vision/eval-v2/key.json."""
from collections import defaultdict
import json
from pathlib import Path

EVAL_DIR = Path("C:/Users/ad/Code/thuyetminh-video-trung-quoc/work/qa-vision/eval-v2")
WEIGHTS = {"heavy": 10, "medium": 5, "light": 1}


def main():
    key = {item["id"]: item for item in json.loads((EVAL_DIR / "key.json").read_text(encoding="utf-8"))}
    grades = json.loads((EVAL_DIR / "grades.json").read_text(encoding="utf-8"))

    by_film = defaultdict(lambda: {
        "total": 0, "v2_better": 0, "base_better": 0, "tie": 0, "both_wrong": 0,
        "v2_penalty": 0, "base_penalty": 0, "v2_heavy": 0, "base_heavy": 0,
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
            st["v2_penalty"] += wt
            st["base_penalty"] += wt
            if sev == "heavy":
                st["v2_heavy"] += 1
                st["base_heavy"] += 1
            res = "both_wrong"
        elif w in ("A", "B"):
            win_arm = item[f"{w}_arm"]
            if win_arm == "v2":
                st["v2_better"] += 1
                st["base_penalty"] += wt
                if sev == "heavy":
                    st["base_heavy"] += 1
                res = "v2"
            else:
                st["base_better"] += 1
                st["v2_penalty"] += wt
                if sev == "heavy":
                    st["v2_heavy"] += 1
                res = "base"
        else:
            raise ValueError(f"Unknown winner {w!r}")
        details.append({
            "id": g["id"], "film": film, "winner": res, "severity": sev, "reason": g.get("reason", ""),
            "base_vi": item["base_1_vi"], "v2_vi": item["v2_1_vi"],
            "base_sp": item["base_1_sp"], "v2_sp": item["v2_1_sp"], "v2_seen": item["v2_1_seen"],
        })

    tot = {k: sum(by_film[f][k] for f in by_film) for k in next(iter(by_film.values()))}
    print(f"{'Film':6s} {'N':>3s} {'v2+':>4s} {'base+':>5s} {'=':>3s} {'bothX':>5s} {'basePen':>7s} {'v2Pen':>5s} {'baseH':>5s} {'v2H':>3s}")
    for film in sorted(by_film):
        s = by_film[film]
        print(f"{film:6s} {s['total']:3d} {s['v2_better']:4d} {s['base_better']:5d} {s['tie']:3d} {s['both_wrong']:5d} "
              f"{s['base_penalty']:7d} {s['v2_penalty']:5d} {s['base_heavy']:5d} {s['v2_heavy']:3d}")
    print(f"{'TOTAL':6s} {tot['total']:3d} {tot['v2_better']:4d} {tot['base_better']:5d} {tot['tie']:3d} {tot['both_wrong']:5d} "
          f"{tot['base_penalty']:7d} {tot['v2_penalty']:5d} {tot['base_heavy']:5d} {tot['v2_heavy']:3d}")

    (EVAL_DIR / "scored.json").write_text(json.dumps({"summary": dict(by_film), "total": tot, "details": details},
                                                    ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
