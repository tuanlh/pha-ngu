"""Listening page that decides between translations with and without the voice letters (T092) on a second film.

Run from work/e5-diarization with the app's .venv (needs out/<job>.campplus-lines.npz, voice_ids/<job>.npz, ffmpeg):
    python make_compare_page.py 17992 "tập 269–297" --with p2-ids1 p2-ids2 --without p2-off1 p2-off2

The pairs are adjacent lines on which the two arms disagree about "same speaker or not" (type X: a listener's answer
is right for one arm and wrong for the other), plus a few drawn from the voice clusters themselves (type V), to see how
often the clustering is right on a film its threshold was not chosen on. The page shows no model label; the key, written
apart from it, keeps what each arm and the clustering said.
"""
import argparse, json, os, random, sys
from pathlib import Path

from jobs import JOBS, W, load_lines
from make_listen_page import build

X_PAIRS, V_EACH, MAX_GAP_MS = 30, 6, 3000


def speaker(row):
    name = str(row.get('speaker_guess') or '').partition('>')[0].strip()
    return {'张二苟': '张二狗', '?': ''}.get(name, name)


def same(rows, i):
    """Whether this run gives lines i-1 and i (0-based) to one speaker; None when it names no one for either."""
    a, b = speaker(rows[i - 1]), speaker(rows[i])
    return (a == b) if a and b else None


def voices(job):
    """{index: (block, letter)} as the app would tag the lines."""
    root = Path(__file__).resolve().parent
    while not (root / 'backend').is_dir():
        root = root.parent
    sys.path.insert(0, str(root / 'backend'))
    import cloud_translate as ct
    from subtitle_evidence import apply_evidence, load_evidence
    folder = os.path.join(W, JOBS[job])
    lines = ct.normalize_dialogue(json.load(open(os.path.join(folder, 'asr.json'), encoding='utf-8')))
    evidence = load_evidence(os.path.join(folder, 'subtitles.json'))
    if evidence:
        lines = apply_evidence(lines, evidence)
    os.environ['DUB_CLOUD_VOICE_IDS'] = os.path.abspath(f'voice_ids/{job}.npz')
    ct.check_voice_file(lines)
    embeddings = ct.voice_embeddings()
    found = {}
    for block, (start, end) in enumerate(ct.plan_batches(lines)):
        found.update({i: (block, letter) for i, letter in ct.voice_letters(lines, start, end, embeddings).items()})
    return found, len(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('job')
    ap.add_argument('film')
    ap.add_argument('--with', dest='with_', nargs='+', required=True)
    ap.add_argument('--without', nargs='+', required=True)
    args = ap.parse_args()
    lines, _ = load_lines(args.job)
    letters, count = voices(args.job)
    arms = {name: json.load(open(f'runs/{name}/translation.json', encoding='utf-8'))
            for name in args.with_ + args.without}
    assert all(len(rows) == count == len(lines) for rows in arms.values()), 'runs and job do not have the same lines'

    rows, strong, weak = [], [], []
    for i in range(1, len(lines)):
        if lines[i]['start_ms'] - lines[i - 1]['end_ms'] > MAX_GAP_MS or i not in letters or i - 1 not in letters:
            continue
        a, b = letters[i - 1], letters[i]
        row = {'i': lines[i]['idx'], 'cluster_same': (a[1] == b[1]) if a[0] == b[0] else None,
               'with': [same(arms[n], i) for n in args.with_], 'without': [same(arms[n], i) for n in args.without],
               'labels': {n: [speaker(arms[n][i - 1]), speaker(arms[n][i])] for n in arms}}
        rows.append(row)
        on = [v for v in row['with'] if v is not None]
        off = [v for v in row['without'] if v is not None]
        if not on or not off:
            continue
        if len(set(on)) == 1 and len(set(off)) == 1 and on[0] != off[0]:
            (strong if len(on) == len(args.with_) and len(off) == len(args.without) else weak).append(row)

    rng = random.Random(4242)
    picked = rng.sample(strong, min(X_PAIRS, len(strong)))
    picked += rng.sample(weak, min(X_PAIRS - len(picked), len(weak)))
    used = {row['i'] for row in picked}
    for row in picked:
        row['type'] = 'X'
    for wanted in (False, True):
        pool = [row for row in rows if row['i'] not in used and row['cluster_same'] is wanted]
        for row in rng.sample(pool, min(V_EACH, len(pool))):
            picked.append({**row, 'type': 'V'})
    rng.shuffle(picked)
    print('adjacent pairs', len(rows), '| arms disagree: every run', len(strong), '+ runs that named both', len(weak))
    build(args.job, args.film, picked, {line['idx']: line for line in lines},
          lambda r, a, b: {k: r[k] for k in ('type', 'cluster_same', 'with', 'without', 'labels')})


if __name__ == '__main__':
    main()
