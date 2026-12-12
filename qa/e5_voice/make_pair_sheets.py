import json, random, os
from jobs import JOBS, W
from pairs import pair_table
os.makedirs('sheets',exist_ok=True); os.makedirs('sheets-key',exist_ok=True)
def mmss(ms): s=ms/1000; return f'{int(s//60)}:{s%60:04.1f}'
N=40; summary={}
for key in ('22496','17992','4588'):
    rows,lines=pair_table(key)
    byidx={l['idx']:l for l in lines}
    flag=[r for r in rows if r['type']]
    rng=random.Random(777+int(key))
    flag_pick=rng.sample(flag,min(N,len(flag)))
    agree=[r for r in rows if not r['type'] and ((r['same_model'] and r['sim']>=0.6) or ((not r['same_model']) and r['sim']<=0.35))]
    ctrl=rng.sample(agree,max(0,N-len(flag_pick)))
    items=[('flag',r) for r in flag_pick]+[('control',r) for r in ctrl]
    rng.shuffle(items)
    bible=json.load(open(os.path.join(W,JOBS[key],'translation.json.final-bible.json'),encoding='utf-8'))['bible']
    roster='\n'.join(f"- {c['zh']} ({c['vi']}, {c.get('gender','?')}): {c.get('role','')}" for c in bible.get('characters',[]))
    out=[f"# Blind sheet E5 (pairs) — segment {key}\n",
         "Task: for each item, two consecutive subtitle lines are marked ►1 and ►2. Decide from the dialogue alone whether they are spoken by the SAME person or by DIFFERENT people "
         "(who asks, who answers, who is addressed, forms of address). Answer `same`, `different` or `unclear`; if you can tell, also name the speaker of each line from the roster. "
         "Do not open any other file in this folder; the answer key is elsewhere on purpose.\n",
         f"Film summary: {bible.get('summary','')}\n\nRoster (Film Bible):\n{roster}\n"]
    keyrows=[]
    for n,(kind,r) in enumerate(items,1):
        i=r['i']
        out.append(f"\n## Item {n}  (lines {i-1}-{i}, {mmss(byidx[i]['start_ms'])})\n")
        for j in range(max(1,i-5),min(len(lines),i+4)+1):
            m=byidx[j]; mark='►1' if j==i-1 else ('►2' if j==i else '  ')
            out.append(f"{mark} [{j}] {mmss(m['start_ms'])}  {m['zh']}")
        out.append("\nAnswer: same / different / unclear   (speakers: ► 1 = ?, ►2 = ?)\n")
        keyrows.append({'item':n,'kind':kind,'pair':[i-1,i],'voice_sim':r['sim'],'type':r['type'],'model_says_same':r['same_model'],
                        'model_labels':[byidx[i-1]['model_spk'],byidx[i]['model_spk']],'pyannote_same':r['py_same'],'zh':[byidx[i-1]['zh'],byidx[i]['zh']]})
    open(f'sheets/{key}-blind.md','w',encoding='utf-8').write('\n'.join(out))
    json.dump(keyrows,open(f'sheets-key/{key}-key.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    summary[key]={'flagged_total':len(flag),'sampled_flag':len(flag_pick),'controls':len(ctrl),'items':len(items)}
print(json.dumps(summary,indent=1))
