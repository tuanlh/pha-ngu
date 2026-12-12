"""Replay only the cloud review of 22496 on its saved translation, with or without the voice hints.

The draft ("main", "label" and repair requests) is answered from the saved translation, so the same production code
(translate_batch) runs and only the review requests go to the cloud: the difference between arms is the hint.

    python replay_review.py <out.json> [hints.json]      (from the repo root)
"""
import json, os, re, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
JOB = ROOT / 'work' / '00000000000001796953328436292500-22496'

import cloud_translate as ct          # noqa: E402
import name_variants                  # noqa: E402
from cloud import Client              # noqa: E402
from profiles import load_profile     # noqa: E402
from subtitle_evidence import apply_evidence, load_evidence  # noqa: E402


class Replay:
    def __init__(self, real, rows):
        self.real, self.rows, self.failed = real, rows, 0

    def __getattr__(self, name):
        return getattr(self.real, name)

    def chat(self, system, user, **kwargs):
        kind = (kwargs.get('tag') or {}).get('kind', '')
        if kind.startswith('review'):
            try:
                return self.real.chat(system, user, **kwargs)
            except Exception:
                self.failed += 1  # translate_batch skips a failed review silently: this run must not be scored
                raise
        block = user.split('Translate these lines', 1)[1]
        numbers = [int(n) for n in re.findall(r'^(\d+)\|', block, re.M)]
        return '\n'.join(f"{n}|{self.rows[n - 1].get('speaker_guess') or '?>?'}|{self.rows[n - 1]['vi']}" for n in numbers), False


def main(out, hints=None):
    os.environ.pop('DUB_CLOUD_VOICE_HINTS', None)
    if hints:
        os.environ['DUB_CLOUD_VOICE_HINTS'] = str(Path(hints).resolve())
    rows = json.load(open(JOB / 'translation.json.pre-speaker-fix', encoding='utf-8'))
    bible = json.load(open(JOB / 'translation.json.final-bible.json', encoding='utf-8'))['bible']
    profile = load_profile(bible['profile']['id'])
    lines = ct.normalize_dialogue(json.load(open(JOB / 'asr.json', encoding='utf-8')))
    evidence = load_evidence(str(JOB / 'subtitles.json'))
    if evidence:
        lines = apply_evidence(lines, evidence)
    lines = [{**l, 'budget': ct.syllable_budget(s)} for l, s in zip(lines, ct.reading_slots(lines), strict=True)]
    raw = json.load(open(JOB / 'translation.json.cloud-bible.json', encoding='utf-8'))['bible']
    lines = ct.apply_fixes(lines, raw.get('homophone_fixes'))
    lines = name_variants.apply_mapping(lines, bible.get('name_variants') or {})
    assert len(lines) == len(rows)
    client = Replay(Client(), rows)
    system = ct.dialogue_system(bible, profile)
    done, labels, stats, started = {}, {}, {}, time.time()
    for start, end in ct.plan_batches(lines):
        vi, who = ct.translate_batch(client, lines, start, end, done, bible, profile, system, labels, stats)
        done.update(vi)
        labels.update(who)
        print(f'{start + 1}-{end} done, {round(time.time() - started)} s', flush=True)
    result = [{**r, 'vi': done[i], 'speaker_guess': labels.get(i, '')} for i, r in enumerate(rows)]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    json.dump(result, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('stats', json.dumps(stats, ensure_ascii=False))
    if client.failed:
        Path(out).unlink()
        raise SystemExit(f'{client.failed} review requests failed: run discarded')


if __name__ == '__main__':
    main(*sys.argv[1:3])
