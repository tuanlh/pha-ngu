"""Research probe: does cross-lingual sentence similarity (zh vs vi) separate meaning errors from good lines?

Scores the hand-labelled sample in work/qa-meaning/sample.json with a multilingual encoder on the CPU and
prints AUROC plus the false alarms needed to reach each recall level. No film-specific rules.

  python qa/meaning_embed.py [--model sentence-transformers/LaBSE] [--pooling cls|mean]
"""
import argparse
import json
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]


def embed(model, tokenizer, texts, pooling):
    vectors = []
    for start in range(0, len(texts), 32):
        batch = tokenizer(texts[start:start + 32], padding=True, truncation=True, max_length=128, return_tensors="pt")
        with torch.no_grad():
            out = model(**batch)
        if pooling == "pooler":
            v = out.pooler_output
        elif pooling == "cls":
            v = out.last_hidden_state[:, 0]
        else:
            mask = batch["attention_mask"].unsqueeze(-1).float()
            v = (out.last_hidden_state * mask).sum(1) / mask.sum(1)
        vectors.append(torch.nn.functional.normalize(v, dim=-1))
    return torch.cat(vectors)


def auroc(pos, neg):
    """Probability that an error line scores lower similarity than a good line."""
    wins = sum((p < n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def report(name, scored):
    errors = [s for s, label in scored if label == "error"]
    good = [s for s, label in scored if label == "ok"]
    print(f"{name}: AUROC={auroc(errors, good):.3f}")
    ranked = sorted(scored)
    for want in (3, 6, 9, 12):
        caught = fp = 0
        for score, label in ranked:
            caught += label == "error"
            fp += label == "ok"
            if caught >= want:
                break
        print(f"  recall {want}/{len(errors)}: false alarms {fp}/{len(good)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="sentence-transformers/LaBSE")
    parser.add_argument("--pooling", default="pooler")
    parser.add_argument("--dump", default="")
    args = parser.parse_args()
    sample = [x for x in json.loads((ROOT / "work/qa-meaning/sample.json").read_text(encoding="utf-8"))
              if x["label"] != "minor"]
    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModel.from_pretrained(args.model).eval()
    zh = embed(model, tokenizer, [x["zh"] for x in sample], args.pooling)
    vi = embed(model, tokenizer, [x["vi"] for x in sample], args.pooling)
    sims = (zh * vi).sum(-1).tolist()
    report(f"{args.model} ({args.pooling})", list(zip(sims, [x["label"] for x in sample])))
    if args.dump:
        rows = [{**x, "sim": round(s, 4)} for x, s in zip(sample, sims)]
        Path(args.dump).write_text(json.dumps(sorted(rows, key=lambda r: r["sim"]), ensure_ascii=False, indent=1),
                                   encoding="utf-8")


if __name__ == "__main__":
    main()
