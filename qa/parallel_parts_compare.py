"""Compare the baseline job translation, a sequential rerun and a parallel-parts run of the same clip.

  python qa/parallel_parts_compare.py <job folder> <seq folder> <parts folder> [boundary window]

Prints run time and tokens, how many lines differ between each pair of versions (the sequential rerun against the
original job is the run-to-run noise), and the lines around each part boundary side by side."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import cloud_translate as ct  # noqa: E402


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def norm(text):
    return re.sub(r"[\W_]+", " ", (text or "").lower()).strip()


def main():
    job, seq, parts = (Path(p) for p in sys.argv[1:4])
    window = int(sys.argv[4]) if len(sys.argv) > 4 else 6
    base, again, par = (load(p / "translation.json") for p in (job, seq, parts))
    lines = ct.normalize_dialogue(load(job / "asr.json"))
    plan = ct.plan_even_parts(lines, ct.plan_batches(lines), 10)
    cuts = [part[0][0] for part in plan[1:]]
    print("lines", len(base), "part cuts", cuts)
    for name, folder in (("job", job), ("seq", seq), ("parts", parts)):
        stats = load(folder / ("run-stats.json" if (folder / "run-stats.json").exists() else "translation.json.cloud-stats.json"))
        print(name, {k: stats.get(k) for k in ("translate_seconds", "wall_seconds", "requests", "input_tokens", "output_tokens", "cached_tokens", "review_changes", "retries")})

    def diff(a, b, label):
        same = sum(1 for x, y in zip(a, b) if norm(x["vi"]) == norm(y["vi"]))
        print(f"{label}: identical {same}/{len(a)} = {100 * same / len(a):.1f}%")

    diff(base, again, "job vs seq-rerun (noise)")
    diff(base, par, "job vs parts")
    diff(again, par, "seq-rerun vs parts")
    bible = load(job / "translation.json.final-bible.json")["bible"]
    edges = [0, *cuts, len(base)]

    def problems(rows):
        found = [bool(ct.line_problems(lines[i], row["vi"], bible)) for i, row in enumerate(rows)]
        return [sum(found[a:b]) for a, b in zip(edges, edges[1:])]

    for name, rows in (("job", base), ("seq", again), ("parts", par)):
        print(f"{name}: lines with a deterministic problem per part {problems(rows)}")

    def self_words(rows):
        table = {}
        for part, (a, b) in enumerate(zip(edges, edges[1:])):
            for row in rows[a:b]:
                who = row.get("speaker_guess") or "?"
                for word in ct.self_words(row["vi"]):
                    table.setdefault(who, {}).setdefault(part, {}).setdefault(word, 0)
                    table[who][part][word] += 1
        return table

    for name, rows in (("job", base), ("seq", again), ("parts", par)):
        table = self_words(rows)
        shifts = []
        for who, by_part in table.items():
            tops = {part: max(words, key=words.get) for part, words in by_part.items() if sum(words.values()) >= 4}
            if len(set(tops.values())) > 1:
                shifts.append((who, tops))
        print(f"{name}: speakers whose most used self word changes between parts: {shifts}")
    for cut in cuts:
        print(f"\n===== boundary before line {cut + 1} =====")
        for i in range(max(0, cut - window), min(len(base), cut + window)):
            mark = "-----" if i == cut else "     "
            print(f"{mark}{i + 1} ZH  {ct.mandarin(lines[i])}")
            print(f"      job   {base[i]['vi']}")
            print(f"      seq   {again[i]['vi']}")
            print(f"      parts {par[i]['vi']}")


if __name__ == "__main__":
    main()
