"""Ask the cloud model only who says lines 34-38 of job 22496, apart from translating them.

The draft request never gets this right when it labels 57 lines at once (see draft_probe.py). This checks whether the
model can find the speaker when that is the only question, which is what a separate speaker pass would ask.

    python qa/e5_voice/speaker_probe.py <name> <turns|turns-voice|pair|pair-voice> [--n 10] [--model <id>]

    turns        split lines 22-45 into turns and say who speaks each
    turns-voice  the same, with the voice comparison's marks
    pair         is line 34 said by the same person as line 33, or by the listener?
    pair-voice   the same, told that the voice comparison hears another person
"""
import argparse, json, os, re, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import draft_probe as dp              # noqa: E402  (puts backend/ on sys.path and sets DUB_WORK_DIR)

FIRST, LAST = 22, 45
SYSTEM = ('You are a script editor for a Chinese drama. The transcript comes from subtitles and speech recognition and '
          'has no speaker names. A change of speaker can happen with no pause and between two voices of the same gender. '
          'Work only from the story and the lines.')
TURNS = ('Who speaks each of lines {first}-{last}? Answer with one row per line, `number|speaker>listener`, with '
         'Chinese names or roles, and nothing else.')
PAIR = ('Line 33 and line 34 follow each other with no pause. Is line 34 said by the same person as line 33, or by the '
        'person line 33 was said to? Weigh the reasons for both before you decide. Answer with one line: `SAME` or '
        '`OTHER`, then the name of who says line 34.')
VOICE_NOTE = 'A comparison of the two voices hears another person at line 34 than at line 33. It is right most of the time, not always.'


def question(kind):
    client = dp.Client()
    bible = json.load(open(dp.JOB / 'translation.json.final-bible.json', encoding='utf-8'))['bible']
    lines = dp.job_lines(bible)
    rows = []
    for i in range(FIRST - 1, LAST):
        line = lines[i]
        rows.append(f"{i + 1}|[{dp.ct.voice(line)}] {dp.ct.mandarin(line)}")
        if i == 33 and kind == 'turns-voice':
            rows[-1] += '   (voice check: sounds like another person than line 33)'
    cast = '\n'.join(f"{c['zh']} ({c.get('role', '')})" for c in bible.get('characters') or []
                     if c['zh'] in ('张二狗', '胡堂主', '王将军'))
    ask = TURNS.format(first=FIRST, last=LAST) if kind.startswith('turns') else PAIR
    if kind == 'pair-voice':
        ask = VOICE_NOTE + '\n' + ask
    user = f"Story: {bible['summary']}\n\nCharacters:\n{cast}\n\nLines:\n" + '\n'.join(rows) + '\n\n' + ask
    return client, user


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('name')
    ap.add_argument('kind', choices=['turns', 'turns-voice', 'pair', 'pair-voice'])
    ap.add_argument('--n', type=int, default=10)
    ap.add_argument('--model')
    args = ap.parse_args()
    client, user = question(args.kind)
    if args.model:
        client.config['model'] = args.model
    folder = dp.OUT / args.name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'prompt.txt').write_text(SYSTEM + '\n\n=====\n\n' + user, encoding='utf-8')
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
            text, truncated = client.chat(SYSTEM, user, max_tokens=1500)
        except Exception as exc:
            print(f'{k:02d} failed: {exc}', flush=True)
            return None
        row = {'model': client.model, 'truncated': truncated, 'answer': text, 'thinking': local.thinking}
        path.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding='utf-8')
        return row

    with ThreadPoolExecutor(max_workers=3) as pool:
        rows = list(pool.map(one, range(1, args.n + 1)))
    right = total = 0
    for k, row in enumerate(rows, 1):
        if not row or not row['answer'].strip():
            continue
        if args.kind.startswith('turns'):
            said = dict(re.findall(r'^\s*(\d+)\s*[|｜]\s*([^>＞\n]*)', row['answer'], re.M))
            who = [said.get(str(i), '?').strip() for i in range(34, 39)]
            ok, shown = all(w == dp.SPEAKER for w in who), '/'.join(who)
        else:
            verdict = row['answer'].strip().splitlines()[0]  # a model may add its reasons below, naming everyone
            ok, shown = 'OTHER' in verdict.upper() and dp.SPEAKER in verdict, verdict[:60]
        total += 1
        right += ok
        print(f'{k:02d} {shown} thinking={len(row["thinking"])}')
    print(f'{args.name}: {right}/{total} right (model {client.model}, tokens {client.usage})')


if __name__ == '__main__':
    main()
