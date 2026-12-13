"""Score Tuan's listening answers on the second film (T092), and the voice clustering on both listened films.

    python score_compare.py          (from any folder, with the app's .venv)

Reads listen-17992-{key.json,answers.txt} and listen-22496-{key.json,answers.txt} here, plus each job's asr.json,
subtitles.json and work/e5-diarization/voice_ids/<job>.npz. No cloud request.
"""
import collections, json, math, os, re, sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / 'backend'))
import cloud_translate as ct
from subtitle_evidence import apply_evidence, load_evidence

JOBS = {'22496': '00000000000001796953328436292500-22496', '17992': '00000000000001796954467018072100-17992'}
RUNS = {'with': ['p3-ids1', 'p3-ids2'], 'without': ['p3-off1', 'p3-off2']}


def answered(job):
    """[(key row, truly the same speaker)] for the pairs answered "same" or "different"."""
    key = json.load(open(HERE / f'listen-{job}-key.json', encoding='utf-8'))
    text = (HERE / f'listen-{job}-answers.txt').read_text(encoding='utf-8')
    heard = {int(n): (lines, a) for n, lines, a in re.findall(r'(\d+)\[(\d+-\d+)\]=([CK?])', text)}
    out = []
    for k in key:
        if k['item'] not in heard:
            continue
        lines, answer = heard[k['item']]
        assert lines == f"{k['pair'][0]}-{k['pair'][1]}", (job, k['item'], lines, k['pair'])
        if answer != '?':
            out.append((k, answer == 'C'))
    return out


def said(values):
    """What an arm says about a pair whose runs agree (runs naming no speaker ignored)."""
    return next(v for v in values if v is not None)


def score_translations(pairs):
    x = [(k, t) for k, t in pairs if k['type'] == 'X']
    right = {arm: sum(said(k[arm]) == t for k, t in x) for arm in RUNS}
    n = len(x)
    wins = right['with']  # on an X pair the arms are opposite, so each answer is right for exactly one
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(max(wins, n - wins), n + 1)) / 2 ** n)
    different = sum(not t for _, t in x)
    print(f"X pairs {n}: with letters right {right['with']}, without {right['without']} (sign test p={p:.2f});",
          f'truly different {different}, so always answering "different" scores {different}/{n}')
    for value in (False, True):
        group = [(k, t) for k, t in x if said(k['with']) is value]
        print(f"  letters arm says {'same' if value else 'different'}: right {sum(t == value for _, t in group)}/{len(group)}")
    for arm, names in RUNS.items():
        for index, name in enumerate(names):
            named = [(k, t) for k, t in pairs if k[arm][index] is not None]
            print(f'  {name}: right {sum(k[arm][index] == t for k, t in named)}/{len(named)} of the answered pairs it named')
    v = [(k, t) for k, t in pairs if k['type'] == 'V']
    print(f"V pairs: cluster right {sum(k['cluster_same'] == t for k, t in v)}/{len(v)}")
    for value in (True, False):
        group = [t for k, t in v if k['cluster_same'] is value]
        print(f"  cluster says {'same' if value else 'different'}: right {sum(t == value for t in group)}/{len(group)}")
    follows = collections.Counter()
    for k, _ in pairs:
        values = {i for i in k['with'] if i is not None}
        if k['cluster_same'] is not None and len(values) == 1:
            follows[values.pop() == k['cluster_same']] += 1
    print(f'letters arm agrees with the clustering on {follows[True]}/{sum(follows.values())} pairs')


def sweep(job, pairs):
    folder = ROOT / 'work' / JOBS[job]
    lines = ct.normalize_dialogue(json.load(open(folder / 'asr.json', encoding='utf-8')))
    evidence = load_evidence(str(folder / 'subtitles.json'))
    if evidence:
        lines = apply_evidence(lines, evidence)
    os.environ['DUB_CLOUD_VOICE_IDS'] = str(ROOT / 'work' / 'e5-diarization' / 'voice_ids' / f'{job}.npz')
    ct.check_voice_file(lines)
    embeddings = ct.voice_embeddings()
    blocks = ct.plan_batches(lines)
    same = sum(t for _, t in pairs)
    print(f'{job}: answered pairs {len(pairs)} ({same} same, {len(pairs) - same} different)')
    for distance in (0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8):
        ct.VOICE_DISTANCE = distance
        letters = {}
        for block, (start, end) in enumerate(blocks):
            letters.update({i: (block, x) for i, x in ct.voice_letters(lines, start, end, embeddings).items()})
        found = collections.Counter()
        for k, truth in pairs:
            a, b = k['pair'][0] - 1, k['pair'][1] - 1
            if a in letters and b in letters and letters[a][0] == letters[b][0]:
                found[(letters[a][1] == letters[b][1], truth)] += 1
        total = sum(found.values())
        print(f'  distance {distance}: right {found[True, True] + found[False, False]}/{total}'
              f' | says same {found[True, True]}/{found[True, True] + found[True, False]}'
              f' | says different {found[False, False]}/{found[False, False] + found[False, True]}')
    for truth in (True, False):
        cosines = []
        for k, t in pairs:
            u, v = (embeddings.get(lines[i - 1]['start_ms']) for i in k['pair'])
            if t == truth and u is not None and v is not None:
                cosines.append(float(u @ v))
        print(f"  median cosine of the two lines when truly {'same' if truth else 'different'}: {np.median(cosines):.2f}")


if __name__ == '__main__':
    score_translations(answered('17992'))
    for job in JOBS:
        sweep(job, answered(job))
