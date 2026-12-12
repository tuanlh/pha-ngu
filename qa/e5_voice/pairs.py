import numpy as np, collections
from jobs import load_lines
from analyze import norm_name
from disagree import pyannote_labels
def pair_table(key, lo=0.40, hi=0.65, max_gap_ms=3000):
    lines,_=load_lines(key); z=np.load(f'out/{key}.campplus-lines.npz'); E=z['embs']; ok=z['ok']
    En=E/np.maximum(np.linalg.norm(E,axis=1,keepdims=True),1e-9)
    lab=[norm_name(l['model_spk']) if l['model_spk'] not in('','?') else None for l in lines]
    py=pyannote_labels(key)
    rows=[]
    for i in range(1,len(lines)):
        if not(ok[i] and ok[i-1] and lab[i] and lab[i-1]): continue
        gap=lines[i]['start_ms']-lines[i-1]['end_ms']
        if gap>max_gap_ms: continue
        s=float(En[i]@En[i-1]); same_model=lab[i]==lab[i-1]
        t=None
        if same_model and s<=lo: t='S'   # model: same speaker, voice: different
        if (not same_model) and s>=hi: t='D'  # model: different, voice: same
        py_same=None if (py[i] is None or py[i-1] is None) else py[i]==py[i-1]
        rows.append({'i':lines[i]['idx'],'sim':round(s,3),'same_model':same_model,'type':t,'py_same':py_same,'gap':gap})
    return rows,lines
if __name__=='__main__':
    for key in ('22496','17992','4588'):
        rows,_=pair_table(key)
        sims=np.array([r['sim'] for r in rows])
        sm=np.array([r['same_model'] for r in rows])
        print(key,'pairs',len(rows),'median sim same-model',np.median(sims[sm]).round(2),'diff-model',np.median(sims[~sm]).round(2))
        print('  type S',sum(r['type']=='S' for r in rows),'type D',sum(r['type']=='D' for r in rows),
              '| S with pyannote also different',sum(1 for r in rows if r['type']=='S' and r['py_same']==False),
              '| D with pyannote also same',sum(1 for r in rows if r['type']=='D' and r['py_same']==True))
        print('  gt 33->34 sim',[r for r in rows if r['i'] in(34,35,38,39)])
