"""Can MetricX-24 (reference-free QE) find the lines Claude marked as translation errors?

  python qa/metricx_flag_test.py <metricx model dir> <mT5 tokenizer dir> <metricx code dir> <out.json>

Scores every line of the six 30-minute clips from `work/qa-profiles-30min/<clip>/translation.json` (the lines that
`work/qa-claude-review/errors.csv` labels, 4,357 lines, 922 with an error) and reports the area under the ROC curve
and how many labelled errors are caught when the worst X% of lines are flagged. Source = Chinese, candidate = Vietnamese.
"""
import csv
import json
from pathlib import Path
import sys

import torch
import transformers

ROOT = Path(__file__).resolve().parents[1]
CLIPS = {"Linh Hồ P1T1": "p1t1", "Linh Hồ P1T2": "p1t2", "Linh Hồ P2T1": "p2t1", "Cóc Vàng": "coc",
         "Lưu Dân": "luu", "Vạn Yêu": "van"}


def auroc(scores, labels):
    pairs = sorted(zip(scores, labels))
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        mean_rank = (i + j + 1) / 2
        rank_sum += mean_rank * sum(label for _, label in pairs[i:j])
        i = j
    positives = sum(labels)
    negatives = len(labels) - positives
    return (rank_sum - positives * (positives + 1) / 2) / (positives * negatives)


def main(model_dir, tokenizer_dir, code_dir, out):
    sys.path.insert(0, str(code_dir))
    import models  # MT5ForRegression, Google's reference code

    errors = {}
    with open(ROOT / "work/qa-claude-review/errors.csv", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            errors[(CLIPS[row["phim"]], int(row["dòng"]))] = row["mức"]
    rows = []
    for name in CLIPS.values():
        lines = json.loads((ROOT / f"work/qa-profiles-30min/{name}/translation.json").read_text(encoding="utf-8"))
        for i, line in enumerate(lines):
            if line.get("vi"):
                rows.append({"clip": name, "i": i, "zh": line["zh"], "vi": line["vi"], "sev": errors.get((name, i), "")})
    tokenizer = transformers.AutoTokenizer.from_pretrained(tokenizer_dir, use_fast=False)
    model = models.MT5ForRegression.from_pretrained(model_dir, torch_dtype=torch.bfloat16).to("cuda").eval()
    scores = []
    for start in range(0, len(rows), 32):
        batch = rows[start:start + 32]
        texts = [f"source: {r['zh']} candidate: {r['vi']}" for r in batch]
        encoded = tokenizer(texts, max_length=1536, truncation=True, padding=False)
        ids = [x[:-1] for x in encoded["input_ids"]]  # MetricX drops the final EOS token
        width = max(len(x) for x in ids)
        input_ids = torch.tensor([x + [0] * (width - len(x)) for x in ids]).to("cuda")
        mask = torch.tensor([[1] * len(x) + [0] * (width - len(x)) for x in ids]).to("cuda")
        with torch.inference_mode():
            scores += [float(v) for v in model(input_ids=input_ids, attention_mask=mask, use_cache=False).predictions.float().cpu()]
    for row, score in zip(rows, scores):
        row["score"] = score  # 0 best, 25 worst
    for label, positive in (("any error", lambda r: bool(r["sev"])),
                            ("medium+severe", lambda r: r["sev"] in ("nặng", "vừa")),
                            ("severe", lambda r: r["sev"] == "nặng")):
        labels = [int(positive(r)) for r in rows]
        order = sorted(range(len(rows)), key=lambda k: -rows[k]["score"])
        caught = {}
        for share in (0.10, 0.20, 0.30):
            top = order[:int(len(rows) * share)]
            caught[f"top {int(share * 100)}%"] = f"{sum(labels[k] for k in top)}/{sum(labels)}"
        print(f"{label}: AUROC {auroc([r['score'] for r in rows], labels):.3f}  caught {caught}")
    Path(out).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    main(*sys.argv[1:])
