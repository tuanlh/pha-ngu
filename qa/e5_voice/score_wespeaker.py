"""Print speaker-label scores of the whole-film runs with each voice model (T092). From the repo root:

    python qa/e5_voice/score_wespeaker.py
"""
import sys, json
sys.path.insert(0,'qa/e5_voice')
import score_listen as sl, score_compare as sc
def rows(n): return json.load(open(f'work/e5-diarization/runs/{n}/translation.json',encoding='utf-8'))
def stats(n): return json.load(open(f'work/e5-diarization/runs/{n}/translation.json.cloud-stats.json',encoding='utf-8'))
def unknown(t): return sum(not str(r.get('speaker_guess') or '') or str(r.get('speaker_guess')).startswith('?') for r in t)
base=json.load(open('work/00000000000001796953328436292500-22496/translation.json.pre-speaker-fix',encoding='utf-8'))
print('22496: agree_40 | lines34_38 | unnamed pairs | ? lines | tagged')
for n in ['r2-off','r3-off','r4-off','ids1','ids2','ids3','w1-22496','w2-22496']:
    t=rows(n); o=sl.score(t,base); s=stats(n)
    print(f"  {n}: {o['agree_40']} | {o['lines34_38_right']}/5 | {o['unlabelled_pairs']} | {unknown(t)} | {s.get('voice_tagged')} split {s.get('split_requests',0)} in {s['input_tokens']} out {s['output_tokens']}")
key=json.load(open('qa/e5_voice/listen-17992-key.json',encoding='utf-8'))
truth={k['item']:t for k,t in sc.answered('17992')}
def same(t,k):
    a,b=(sl.speaker(t[i-1]) for i in k['pair'])
    return (a==b) if a and b else None
print('17992: right/named (X pairs, V pairs, all), ? lines')
for n in ['p3-off1','p3-off2','p3-ids1','p3-ids2','w1-17992','w2-17992']:
    t=rows(n); s=stats(n); out=[]
    for kind in ('X','V',None):
        g=[k for k in key if (kind is None or k['type']==kind) and same(t,k) is not None]
        out.append(f"{sum(same(t,k)==truth[k['item']] for k in g)}/{len(g)}")
    print(f"  {n}: X {out[0]} V {out[1]} all {out[2]} | ? {unknown(t)} | tagged {s.get('voice_tagged')} split {s.get('split_requests',0)} in {s['input_tokens']} out {s['output_tokens']}")
    if n.startswith('w'): print('     line 443:', t[442].get('speaker_guess'), '| 442:', t[441].get('speaker_guess'))
for n in ['w1-22496','w2-22496','ids3','r3-off']:
    t=rows(n); print(n, 'lines 34-38', [t[i-1].get('speaker_guess') for i in range(34,39)]); print('    ', [t[i-1].get('vi') for i in (34,38)])
