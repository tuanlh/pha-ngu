"""Send one draft request of job 22496 (the block that holds lines 34-38) many times and keep the model's thinking.

The prompt is built by the production code (translate_batch is run until its first request, which is captured), so what
the model sees is what the app sends. Each answer is saved with its `reasoning_content`, and the speaker labels of
lines 33-38 are tallied: lines 34-38 are the Hall master speaking (胡堂主), as Tuan confirmed.

    python qa/e5_voice/draft_probe.py <name> [--n 10] [--bible <final-bible.json>] [--change <key> ...]

Changes (for finding the cause and trying a fix; none of them is in the app):
    no-summary     the system prompt without the Film Bible's story summary
    neutral-pairs  the system prompt without the xưng hô conventions
    --effort high  more thinking for this one request (the app's DUB_CLOUD_MAIN_REASONING)
    voice-id:<t>   a "[voice X]" tag on every row: the block's lines clustered by voice (CAM++, cosine distance t)
    voice          a "[đổi giọng]" tag on the rows the CAM++ hint marks, and one rule explaining it
    rule:<file>    add the rule in <file> to the system prompt
    summary:<file> replace the story summary with the text in <file>
"""
import argparse, json, os, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
JOB = ROOT / 'work' / '00000000000001796953328436292500-22496'
OUT = ROOT / 'work' / 'e5-diarization' / 'probe'
os.environ.setdefault('DUB_WORK_DIR', str(ROOT / 'work'))

import cloud_translate as ct          # noqa: E402
import name_variants                  # noqa: E402
from cloud import Client              # noqa: E402
from profiles import load_profile     # noqa: E402
from subtitle_evidence import apply_evidence, load_evidence  # noqa: E402

SPEAKER = '胡堂主'          # who says lines 34-38
ANSWER_LINES = range(33, 38)     # 0-based indices of lines 34-38
VOICES = ROOT / 'work' / 'e5-diarization' / 'out' / '22496.campplus-lines.npz'
ID_RULE = ('\n- A row tagged [voice X] was grouped by comparing the recordings: rows with the same letter sound like one '
           'person, rows with different letters like different people. This is often right but not always. Use it: when '
           'some rows of a letter show who that voice is, the other rows of that letter are usually the same person.')
VOICE_RULE = ('\n- A row tagged [đổi giọng] sounds, by a voice comparison, like another person than the row before it. '
              'The check is often right but not always: weigh it when you decide who speaks.')


class Captured(Exception):
    pass


class Capture:
    def __init__(self, real):
        self.real = real

    def __getattr__(self, name):
        return getattr(self.real, name)

    def chat(self, system, user, **kwargs):
        raise Captured(system, user, kwargs)


def job_lines(bible):
    lines = ct.normalize_dialogue(json.load(open(JOB / 'asr.json', encoding='utf-8')))
    evidence = load_evidence(str(JOB / 'subtitles.json'))
    if evidence:
        lines = apply_evidence(lines, evidence)
    lines = [{**l, 'budget': ct.syllable_budget(s)} for l, s in zip(lines, ct.reading_slots(lines), strict=True)]
    raw = json.load(open(JOB / 'translation.json.cloud-bible.json', encoding='utf-8'))['bible']
    lines = ct.apply_fixes(lines, raw.get('homophone_fixes'))
    return name_variants.apply_mapping(lines, bible.get('name_variants') or {})


def draft_request(client, bible_path, changes, hints):
    bible = json.load(open(bible_path, encoding='utf-8'))['bible']
    if 'no-summary' in changes:
        bible = {**bible, 'summary': ''}
    if 'neutral-pairs' in changes:
        bible = {**bible, 'relationships': []}
    for change in changes:
        if change.startswith('summary:'):
            bible = {**bible, 'summary': Path(change[8:]).read_text(encoding='utf-8').strip()}
    profile = load_profile(bible['profile']['id'])
    lines = job_lines(bible)
    start, end = next(b for b in ct.plan_batches(lines) if b[0] <= 33 < b[1])
    assert start == 0, 'the probe only rebuilds the first block'
    system = ct.dialogue_system(bible, profile)
    try:
        ct.translate_batch(Capture(client), lines, start, end, {}, bible, profile, system, {}, {})
    except Captured as caught:
        system, user, kwargs = caught.args
    for change in changes:
        if change.startswith('rule:'):
            rule = '\n' + Path(change[5:]).read_text(encoding='utf-8').strip()
            system = system.replace('\nAnswer with exactly one line', rule + '\nAnswer with exactly one line')
    if 'voice' in changes:
        marked = set(json.load(open(hints, encoding='utf-8'))['voice_change'])
        head, block = user.split('Translate these lines:\n', 1)
        rows = block.split('\n')
        for k, row in enumerate(rows):
            number = row.split('|', 1)[0]
            if number.isdigit() and lines[int(number) - 1]['start_ms'] in marked:
                rows[k] = row.replace('|[', '|[đổi giọng][', 1)
        user = head + 'Translate these lines:\n' + '\n'.join(rows)
        system = system.replace('\nAnswer with exactly one line', VOICE_RULE + '\nAnswer with exactly one line')
    for change in changes:
        if change.startswith('voice-id:'):
            user = tag_rows(user, voice_ids(lines, start, end, float(change[9:])))
            system = system.replace('\nAnswer with exactly one line', ID_RULE + '\nAnswer with exactly one line')
    return lines, start, end, system, user, kwargs


def voice_ids(lines, start, end, threshold):
    """{line number: letter} for the block, letters in order of first appearance; short lines have none."""
    import numpy as np
    from sklearn.cluster import AgglomerativeClustering
    z = np.load(VOICES)
    embs, ok = z['embs'], z['ok']
    assert len(embs) == len(lines)
    embs = embs / np.maximum(np.linalg.norm(embs, axis=1, keepdims=True), 1e-9)
    index = [i for i in range(start, end) if ok[i]]
    found = AgglomerativeClustering(n_clusters=None, distance_threshold=threshold, metric='cosine',
                                    linkage='average').fit(embs[index]).labels_
    letters = {}
    for label in found:
        letters.setdefault(label, chr(65 + len(letters) % 26))
    return {i + 1: letters[label] for i, label in zip(index, found)}


def tag_rows(user, ids):
    head, block = user.split('Translate these lines:\n', 1)
    rows = block.split('\n')
    for k, row in enumerate(rows):
        number = row.split('|', 1)[0]
        if number.isdigit() and int(number) in ids:
            rows[k] = row.replace('|[', f'|[voice {ids[int(number)]}][', 1)
    return head + 'Translate these lines:\n' + '\n'.join(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--bible', default=str(JOB / 'translation.json.final-bible.json'))
    ap.add_argument('--hints', default=str(ROOT / 'work' / 'e5-diarization' / 'hints' / '22496.json'))
    ap.add_argument('--change', action='append', default=[])
    ap.add_argument('--effort', help='thinking effort of this request instead of the app\'s (low, medium, high)')
    ap.add_argument('--model', help='another model of the same API')
    ap.add_argument('--split', help='ask only for lines 29-57, as after a cut-off block, reading lines 1-28 from this translation')
    ap.add_argument('--context-tags', choices=['on', 'off'], default='on', help='with --split: voice letters on lines 1-28 too')
    ap.add_argument('--dry', action='store_true', help='print the prompt and stop')
    args = ap.parse_args()
    client = Client()
    if args.model:
        client.config['model'] = args.model
    lines, start, end, system, user, kwargs = draft_request(client, args.bible, args.change, args.hints)
    if args.split:
        assert end == 57
        rows = json.load(open(args.split, encoding='utf-8'))
        bible = json.load(open(args.bible, encoding='utf-8'))['bible']
        done = {i: rows[i]['vi'] for i in range(28)}
        labels = {i: rows[i].get('speaker_guess', '') for i in range(28)}
        voices = ct.voice_letters(lines, 0, 57, ct.voice_embeddings())
        if args.context_tags == 'off':
            voices = {i: v for i, v in voices.items() if i >= 28}
        user = ct.batch_user(lines, 28, 57, done, bible, load_profile(bible['profile']['id']), list(range(28, 57)),
                             None, labels, None, None, voices)
        start = 28
    if args.effort:
        kwargs = {**kwargs, 'reasoning': args.effort}
    folder = OUT / args.name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'prompt.txt').write_text(system + '\n\n=====\n\n' + user, encoding='utf-8')
    if args.dry:
        print((folder / 'prompt.txt').read_text(encoding='utf-8'))
        return
    local, parse = threading.local(), client._parse

    def keep(result):
        if client.format == 'openai':
            message = result['choices'][0].get('message') or {}
            local.thinking = message.get('reasoning_content') or message.get('reasoning') or ''
        return parse(result)

    client._parse = keep

    def one(k):
        path = folder / f'{k:02d}.json'
        if path.exists():
            return json.loads(path.read_text(encoding='utf-8'))
        local.thinking = ''
        try:
            text, truncated = client.chat(system, user, **kwargs)
        except Exception as exc:
            print(f'{k:02d} failed: {exc}', flush=True)
            return None
        said = {}
        vi = ct.parse_batch(text, list(range(start, end)), said)
        row = {'truncated': truncated, 'answer': text, 'thinking': local.thinking,
               'labels': {i + 1: said.get(i, '') for i in range(21, 39)},
               'vi': {i + 1: vi.get(i, '') for i in range(21, 39)}}
        path.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding='utf-8')
        return row

    todo = list(range(1, args.n + 1))
    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(one, todo))
    right = total = 0
    for k, row in zip(todo, rows):
        if not row or not row['vi'].get('35') and not row['vi'].get(35):
            continue
        labels = {int(a): b for a, b in row['labels'].items()}
        vi = {int(a): b for a, b in row['vi'].items()}
        who = [labels[i + 1].split('>')[0] for i in ANSWER_LINES]
        total += 1
        right += all(w == SPEAKER for w in who)
        print(f"{k:02d} 33={labels[33]} 34..38={'/'.join(who)} 35={vi[35]!r} thinking={len(row['thinking'])}")
    print(f'{args.name}: {right}/{total} runs give lines 34-38 to {SPEAKER} (tokens {client.usage})')


if __name__ == '__main__':
    main()
