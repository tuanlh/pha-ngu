import json, sys, collections
from jobs import load_lines

def assign(lines, segs):
    """For each ASR line: per-cluster overlap seconds using the given diarization segments."""
    segs = sorted(segs, key=lambda s: s['start'])
    res=[]
    for l in lines:
        a,b = l['start_ms']/1000, l['end_ms']/1000
        ov = collections.defaultdict(float)
        for s in segs:
            if s['end']<=a: continue
            if s['start']>=b: break
            ov[s['spk']] += min(b,s['end'])-max(a,s['start'])
        dur = max(b-a,1e-6)
        tot = sum(ov.values())
        ranked = sorted(ov.items(), key=lambda kv:-kv[1])
        top = ranked[0] if ranked else (None,0)
        second = ranked[1] if len(ranked)>1 else (None,0)
        res.append({**l,'cluster':top[0],'cov':min(1.0,tot/dur),'top_share':top[1]/dur,'second':second[0],'second_share':second[1]/dur})
    return res
