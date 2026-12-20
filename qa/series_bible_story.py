"""Verify chapter story notes against exact, numbered dialogue quotes."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from cloud import Client  # noqa: E402
from cloud_translate import _hash, bible_transcript  # noqa: E402
from common import read_json, write_json  # noqa: E402
from refine import extract_json_object  # noqa: E402
from subtitle_timeline import compact  # noqa: E402
from translate import mandarin  # noqa: E402


SYSTEM = """Make story notes in Vietnamese from the numbered Mandarin subtitles/dialogue.
Keep 3 to 7 events necessary to understand later episodes, in the order they happened.
The earlier machine synopsis is an unverified suggestion; correct or omit any idea the dialogue does not support.
If checked facts are provided, use them to disambiguate speakers, aliases and staged accounts.
Distinguish someone's accusation or staged story from an event that really happened. Do not infer who speaks
from an unnamed pronoun alone. A possible name spelling or uncertain relationship belongs in open_questions.
Use the listed preferred names when the same person is established by the dialogue.
Each event must cite one or two exact uninterrupted Chinese substrings copied from its numbered dialogue rows.
Cite two rows if the event depends on connecting who did what. Single quotes that say only 'yes' or a name are
not evidence of an event. Use exactly this JSON schema:
{"events":[{"vi":"Vietnamese statement","evidence":[{"line":1,"quote":"exact Chinese substring"}]}],
"open_questions":["Vietnamese question with relevant line numbers"]}."""


def validate(answer, rows):
    verified = []
    for event in answer.get("events") or []:
        if not isinstance(event, dict) or not isinstance(event.get("evidence"), list):
            continue
        text = str(event.get("vi") or "").strip()
        anchors = []
        for ref in event["evidence"]:
            if not isinstance(ref, dict):
                continue
            number = ref.get("line")
            quote = compact(str(ref.get("quote") or ""))
            if not isinstance(number, int) or not 1 <= number <= len(rows) or len(quote) < 4:
                continue
            row = rows[number - 1]
            if quote in compact(mandarin(row)):
                anchors.append({"line": number, "quote": ref["quote"], "start_ms": row["start_ms"]})
        if text and anchors and len(anchors) == len(event["evidence"]):
            verified.append({"vi": text, "evidence": anchors})
    return verified


def audit(inputs, draft, output, parallel, facts=()):
    output.mkdir(parents=True, exist_ok=True)
    client = Client()
    summaries = {row["id"]: row["summary"] for row in read_json(draft / "chapter-summaries.json")}
    bible = read_json(draft / "bible.json")
    confirmed = {name: r["vi"] for r in bible["characters"] if r.get("locked")
                 for name in [r["zh"], *(r.get("aliases") or [])]}

    def one(part):
        rows = read_json(Path(part["asr"]))
        transcript = bible_transcript(rows)
        known = summaries.get(part["id"], "")
        checked = [fact for fact in facts if fact["episode"] == part["canonical_id"]
                   and part["start_ms"] <= fact["at_ms"] < part["end_ms"]]
        key = _hash([SYSTEM, transcript, confirmed, known, checked, client.model])
        cache = output / f"{part['id']}.json"
        if cache.exists():
            previous = read_json(cache)
            if previous.get("key") == key:
                return previous
        prompt = ("Preferred names: " + json.dumps(confirmed, ensure_ascii=False) +
                  "\nChecked facts: " + json.dumps(checked, ensure_ascii=False) +
                  "\nUnverified synopsis: " + known + "\nNumbered source rows:\n" + transcript)
        for token_limit in (3500, 5500, 8000):
            answer, cut = client.chat(SYSTEM, prompt, temperature=0.15, json_mode=True,
                                      reasoning="none", max_tokens=token_limit,
                                      tag={"kind": "series-story-evidence", "part": part["id"]})
            if not cut:
                try:
                    record = extract_json_object(answer)
                except ValueError:
                    continue
                break
        else:
            raise ValueError(f"Không đọc được lượt soát tóm tắt tại {part['id']}")
        supported = validate(record, rows)
        result = {"id": part["id"], "title": part["title"], "key": key,
                  "start_ms": part["start_ms"], "end_ms": part["end_ms"],
                  "events": supported, "discarded": len(record.get("events") or []) - len(supported),
                  "open_questions": record.get("open_questions") or []}
        write_json(cache, result)
        return result

    parts = [part for part in inputs["sources"] if part["id"] in summaries]
    with ThreadPoolExecutor(max_workers=min(parallel, client.max_concurrent)) as pool:
        results = list(pool.map(one, parts))
    report = {"chapters": results, "events": sum(len(r["events"]) for r in results),
              "requests": client.usage["requests"]}
    write_json(output / "chronology-vi.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("draft", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--parallel", type=int, default=6, choices=range(1, 9))
    parser.add_argument("--facts", type=Path)
    args = parser.parse_args()
    result = audit(read_json(args.inputs), args.draft, args.out, args.parallel,
                   read_json(args.facts) if args.facts else ())
    print(f"{len(result['chapters'])} đoạn, {result['events']} sự kiện có trích lời gốc, "
          f"{result['requests']} yêu cầu cloud.")
