import numpy as np, collections
from jobs import load_lines
from analyze import norm_name
def centroid_flags(key, min_lines=4, margin=0.1, min_own_dur_ms=1500):
    lines,_=load_lines(key); z=np.load(f'out/{key}.campplus-lines.npz'); E=z['embs']; ok=z['ok']
    En=E/np.maximum(np.linalg.norm(E,axis=1,keepdims=True),1e-9)
    lab=[norm_name(l['model_spk']) if l['model_spk'] not in('','?') else None for l in lines]
    groups=collections.defaultdict(list)
    for i,(m,o) in enumerate(zip(lab,ok)):
        if m and o: groups[m].append(i)
    groups={m:v for m,v in groups.items() if len(v)>=min_lines}
    sums={m:En[v].sum(0) for m,v in groups.items()}
    out=[]
    for i,(m,o) in enumerate(zip(lab,ok)):
        if not (m and o) or m not in groups: continue
        sims={}
        for g,v in groups.items():
            s=sums[g]-(En[i] if g==m else 0); n=len(v)-(1 if g==m else 0)
            if n<1: continue
            c=s/np.linalg.norm(s); sims[g]=float(En[i]@c)
        if m not in sims: continue
        other=max(((g,s) for g,s in sims.items() if g!=m),key=lambda t:t[1],default=None)
        if other and other[1]-sims[m]>=margin:
            out.append({**lines[i],'own_sim':round(sims[m],2),'best_other':other[0],'other_sim':round(other[1],2)})
    return out,groups
if __name__=='__main__':
    import sys
    for key in ('22496','17992','4588'):
        for mg in (0.05,0.1,0.15):
            f,g=centroid_flags(key,margin=mg); print(key,'margin',mg,'flagged',len(f),'labels used',len(g),'idx34-38:',[x['idx'] for x in f if 34<=x['idx']<=38])
