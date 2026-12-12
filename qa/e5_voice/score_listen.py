"""Score speaker labels of a translation of 22496 against Tuan's listening answers (40 pairs).

    python score_listen.py <translation.json> [...]      (from any folder)
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
JOB = ROOT / 'work' / '00000000000001796953328436292500-22496'
# Tuan confirmed: lines 34-38 (1:27-1:40) are spoken by the hall master.
TRUTH_LINES, TRUTH_NAME = range(34, 39), '胡堂主'


def pairs():
    key = json.load(open(HERE / 'listen-22496-key.json', encoding='utf-8'))
    text = open(HERE / 'listen-22496-answers.txt', encoding='utf-8').read()
    heard = {int(n): v for n, v in re.findall(r'(\d+)\[\d+-\d+\]=([CK?])', text)}
    return [(k['pair'], k['type'], heard[k['item']]) for k in key]


def speaker(row):
    name = str(row.get('speaker_guess') or '').partition('>')[0].strip()
    return {'张二苟': '张二狗', '?': ''}.get(name, name)


def score(rows, base):
    out = {'flag_diff_split': 0, 'flag_same_split': 0, 'agree_40': 0, 'unlabelled_pairs': 0}
    for (a, b), kind, heard in pairs():
        x, y = speaker(rows[a - 1]), speaker(rows[b - 1])
        if not x or not y:
            out['unlabelled_pairs'] += 1
            continue
        differ = x != y
        out['agree_40'] += differ == (heard == 'K')
        if kind == 'S':
            out['flag_diff_split' if heard == 'K' else 'flag_same_split'] += differ
    out['lines34_38_right'] = sum(speaker(rows[i - 1]) == TRUTH_NAME for i in TRUTH_LINES)
    out['vi_changed_vs_original'] = sum(r['vi'] != b['vi'] for r, b in zip(rows, base))
    out['speaker_changed_vs_original'] = sum(speaker(r) != speaker(b) for r, b in zip(rows, base))
    return out


if __name__ == '__main__':
    base = json.load(open(JOB / 'translation.json.pre-speaker-fix', encoding='utf-8'))
    heard = pairs()
    print('pairs', len(heard), '| flagged heard different', sum(1 for _, k, h in heard if k == 'S' and h == 'K'),
          '| flagged heard same', sum(1 for _, k, h in heard if k == 'S' and h == 'C'))
    for path in sys.argv[1:]:
        rows = json.load(open(path, encoding='utf-8'))
        assert len(rows) == len(base), (path, len(rows), len(base))
        print(path, json.dumps(score(rows, base), ensure_ascii=False))
