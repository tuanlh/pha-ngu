"""Which voice embedding tells "same speaker or not" best on the pairs Tuan has listened to (T092)?

    python compare_embeddings.py campplus= wespeaker=-wespeaker      (from any folder, with the app's .venv)

Each argument is name=suffix of work/e5-diarization/voice_ids/<job><suffix>.npz. With two or more, their mean cosine is
scored too. No cloud request. The pairs were chosen with CAM++'s own verdicts (see make_listen_page.py and
make_compare_page.py), so they are hard cases for it in particular.
"""
import collections, json, os, sys

import numpy as np

import score_compare as sc
from score_compare import ct

DISTANCES = [round(0.30 + 0.025 * i, 3) for i in range(29)]  # 0.30 .. 1.00


def film(job):
    folder = sc.ROOT / 'work' / sc.JOBS[job]
    lines = ct.normalize_dialogue(json.load(open(folder / 'asr.json', encoding='utf-8')))
    evidence = sc.load_evidence(str(folder / 'subtitles.json'))
    if evidence:
        lines = sc.apply_evidence(lines, evidence)
    return lines, sc.answered(job)


def vectors(job, suffix):
    os.environ['DUB_CLOUD_VOICE_IDS'] = str(sc.ROOT / 'work' / 'e5-diarization' / 'voice_ids' / f'{job}{suffix}.npz')
    return ct.voice_embeddings()


def auc(pairs, lines, embeddings):
    """Chance that a same-speaker pair has a higher cosine than a different-speaker pair (0.5 = no information)."""
    same, different = [], []
    for k, truth in pairs:
        u, v = (embeddings.get(lines[i - 1]['start_ms']) for i in k['pair'])
        if u is not None and v is not None:
            (same if truth else different).append(float(u @ v))
    wins = sum((s > d) + 0.5 * (s == d) for s in same for d in different)
    return wins / (len(same) * len(different)), len(same), len(different)


def clustered(pairs, lines, embeddings, distance):
    """(right, scored): the app's per-block clustering at `distance` against the answers."""
    ct.VOICE_DISTANCE = distance
    letters = {}
    for block, (start, end) in enumerate(ct.plan_batches(lines)):
        letters.update({i: (block, x) for i, x in ct.voice_letters(lines, start, end, embeddings).items()})
    right = scored = 0
    for k, truth in pairs:
        a, b = k['pair'][0] - 1, k['pair'][1] - 1
        if a in letters and b in letters and letters[a][0] == letters[b][0]:
            scored += 1
            right += (letters[a][1] == letters[b][1]) == truth
    return right, scored


def main(arguments):
    models = dict(a.split('=', 1) for a in arguments)
    films = {job: film(job) for job in sc.JOBS}
    embeddings = {name: {job: vectors(job, suffix) for job in films} for name, suffix in models.items()}
    if len(models) > 1:
        # Unit vectors side by side, scaled by 1/sqrt(n): their dot product is the mean of the cosines.
        embeddings['mean'] = {}
        for job in films:
            per = [embeddings[name][job] for name in models]
            embeddings['mean'][job] = {
                key: None if any(e.get(key) is None for e in per)
                else np.concatenate([e[key] for e in per]) / np.sqrt(len(per)) for key in per[0]}
    for name, by_job in embeddings.items():
        print(name)
        table = collections.defaultdict(dict)
        for job, (lines, pairs) in films.items():
            value, same, different = auc(pairs, lines, by_job[job])
            for distance in DISTANCES:
                table[job][distance] = clustered(pairs, lines, by_job[job], distance)
            best = max(DISTANCES, key=lambda d: table[job][d][0])
            print(f'  {job}: cosine AUC {value:.2f} ({same} same, {different} different);'
                  f' best clustering {table[job][best][0]}/{table[job][best][1]} at distance {best}')
        for chosen, other in (('22496', '17992'), ('17992', '22496')):
            best = max(DISTANCES, key=lambda d: table[chosen][d][0])
            right, scored = table[other][best]
            print(f'  distance {best} chosen on {chosen}: {right}/{scored} on {other}')


if __name__ == '__main__':
    main(sys.argv[1:] or ['campplus=', 'wespeaker=-wespeaker'])
