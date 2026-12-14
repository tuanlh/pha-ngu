"""E1 (T086): is the Film Bible that the cloud model builds accurate and stable?

  python qa/exp_bible.py <out dir> [--arms none,low] [--builds 3] [clip ...]

For every gold clip and effort arm the bible is built `--builds` times with the app's own `build_bible` (same
prompt, same transcript preparation as `cloud_translate.run`, no profile so the genre is voted too). Output:

  <out>/<clip>/<arm>-<n>.json      the raw bible of each build
  <out>/stability.json             per clip and arm: how much the builds agree (characters, address pairs, genre,
                                   misread fixes) and the size of the bible
  <out>/<clip>/bible-sheet.md      one readable sheet of the first build of each arm, for the reader who scores
                                   it against an answer key written from the transcript alone

Needs only the cloud API (DUB_CLOUD_BASE_URL, DUB_CLOUD_API_KEY, DUB_CLOUD_MODEL); no GPU, no video.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import itertools
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("PYTHONUTF8", "1")

import cloud_translate  # noqa: E402
from cloud import Client  # noqa: E402
from common import read_json, write_json  # noqa: E402
from subtitle_evidence import apply_evidence, load_evidence  # noqa: E402
from profiles import PROFILE_IDS, load_profile, resolve_profile_id  # noqa: E402
from translate import normalize_dialogue  # noqa: E402

GOLD = ROOT / "qa" / "gold"


def clip_lines(clip):
    lines = normalize_dialogue(read_json(GOLD / clip / "asr.json"))
    evidence = load_evidence(str(GOLD / clip / "subtitles.json"))
    return apply_evidence(lines, evidence) if evidence else lines


def finalized(clip, raw):
    """The bible as the translation stage uses it: misread fixes applied, then `finalize` (names, aliases, dedupe)."""
    lines = cloud_translate.apply_fixes(clip_lines(clip), raw.get("homophone_fixes"))
    transcript = "\n".join(cloud_translate.mandarin(row) for row in lines)
    genre = raw.get("genre")
    profile = load_profile(genre if genre in PROFILE_IDS else resolve_profile_id("auto", transcript))
    return cloud_translate.finalize(raw, lines, profile, [])


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 1.0


def facts(bible):
    pairs = {tuple(x.strip() for x in str(r.get("pair", "")).split("→", 1)): (str(r.get("self_vi", "")).lower(), str(r.get("other_vi", "")).lower())
             for r in bible.get("relationships") or []}
    return {
        "characters": {str(c.get("zh")) for c in bible.get("characters") or []},
        "gender": {str(c.get("zh")): c.get("gender") for c in bible.get("characters") or []},
        "pairs": pairs,
        "glossary": {str(g.get("zh")) for g in bible.get("glossary") or []},
        "fixes": {(str(f.get("wrong")), str(f.get("right"))) for f in bible.get("homophone_fixes") or []},
        "genre": bible.get("genre"),
    }


def agreement(builds):
    """Mean pairwise agreement between the builds of one arm."""
    rows = []
    for a, b in itertools.combinations([facts(x) for x in builds], 2):
        shared_pairs = set(a["pairs"]) & set(b["pairs"])
        shared_people = set(a["gender"]) & set(b["gender"])
        rows.append({
            "characters": jaccard(a["characters"], b["characters"]),
            "pair_set": jaccard(a["pairs"], b["pairs"]),
            "pair_words_same": (sum(a["pairs"][k] == b["pairs"][k] for k in shared_pairs) / len(shared_pairs)) if shared_pairs else 1.0,
            "gender_same": (sum(a["gender"][k] == b["gender"][k] for k in shared_people) / len(shared_people)) if shared_people else 1.0,
            "glossary": jaccard(a["glossary"], b["glossary"]),
            "fixes": jaccard(a["fixes"], b["fixes"]),
            "genre_same": 1.0 if a["genre"] == b["genre"] else 0.0,
        })
    return {k: round(sum(r[k] for r in rows) / len(rows), 3) for k in rows[0]} if rows else {}


def sheet(clip, title, arms):
    out = [f"# Bible sheet: {clip} ({title})", ""]
    for arm, builds in arms.items():
        for number, bible in enumerate(builds, 1):
            out += [f"## Arm `{arm}`, build {number} of {len(builds)}", "", f"genre: {bible.get('genre')}", "",
                    f"summary: {bible.get('summary')}", "", "### characters", ""]
            for c in bible.get("characters") or []:
                out.append(f"- {c.get('zh')} → {c.get('vi')} ({c.get('gender')}) role: {c.get('role')}; "
                           f"aliases: {', '.join(c.get('aliases') or [])}")
            out += ["", "### address pairs (speaker → listener: self / other)", ""]
            for r in bible.get("relationships") or []:
                out.append(f"- {r.get('pair')}: {r.get('self_vi')} / {r.get('other_vi')}")
            out += ["", "### glossary", ""]
            for g in bible.get("glossary") or []:
                out.append(f"- {g.get('zh')} → {g.get('vi')} (proper={g.get('proper')}) {g.get('meaning', '')}")
            out += ["", "### misread fixes (wrong → right)", ""]
            for f in bible.get("homophone_fixes") or []:
                out.append(f"- {f.get('wrong')} → {f.get('right')}")
            out.append("")
    return "\n".join(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("clips", nargs="*")
    parser.add_argument("--arms", default="none,low")
    parser.add_argument("--builds", type=int, default=3)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    titles = json.loads((GOLD / "clips.json").read_text(encoding="utf-8"))
    clips = args.clips or list(titles)
    arms = args.arms.split(",")
    out = Path(args.out)
    client = Client()
    jobs = []
    for clip in clips:
        (out / clip).mkdir(parents=True, exist_ok=True)
        for arm in arms:
            for n in range(1, args.builds + 1):
                jobs.append((clip, arm, n))

    def build(job):
        clip, arm, n = job
        path = out / clip / f"{arm}-{n}.json"
        if path.exists():
            return job, read_json(path)
        bible = cloud_translate.build_bible(client, clip_lines(clip), None, titles[clip], reasoning=arm)
        write_json(path, bible)
        print("built", clip, arm, n, flush=True)
        return job, bible

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = dict(pool.map(build, jobs))
    stability = {}
    for clip in clips:
        raw_by_arm = {arm: [results[(clip, arm, n)] for n in range(1, args.builds + 1)] for arm in arms}
        by_arm = {arm: [finalized(clip, raw) for raw in builds] for arm, builds in raw_by_arm.items()}
        for arm, builds in by_arm.items():
            for n, bible in enumerate(builds, 1):
                write_json(out / clip / f"{arm}-{n}.final.json", bible)
        stability[clip] = {arm: {"agreement": agreement(b), "size": {
            "characters": [len(x.get("characters") or []) for x in b], "pairs": [len(x.get("relationships") or []) for x in b],
            "glossary": [len(x.get("glossary") or []) for x in b], "fixes": [len(x.get("homophone_fixes") or []) for x in b],
            "genre": [x.get("genre") for x in b]}, "agreement_raw": agreement(raw_by_arm[arm])} for arm, b in by_arm.items()}
        (out / clip / "bible-sheet.md").write_text(sheet(clip, titles[clip], {"none": by_arm["none"]} if "none" in by_arm else by_arm), encoding="utf-8")
    write_json(out / "stability.json", {"model": client.model, "usage": client.usage, "clips": stability})
    print(json.dumps(stability, ensure_ascii=False, indent=1)[:4000])


if __name__ == "__main__":
    main()
