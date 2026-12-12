import json, sys, collections, numpy as np
from jobs import load_lines
from analyze import norm_name, analyze
from line_cluster import cluster

def line_labels(key, thr):
    lab,En,ok = cluster(key,thr)
    return [int(c) if c>=0 else None for c in lab], En, ok

def pyannote_labels(key, dev='gpu'):
    d=json.load(open(f'out/{key}.pyannote-{dev}.json',encoding='utf-8'))
    segs=d['exclusive'] or d['diarization']
    lines,_=load_lines(key)
    from assign import assign
    A=assign(lines,segs)
    return [a['cluster'] if (a['cluster'] and a['cov']>=0.5 and a['top_share']>=0.6) else None for a in A]

def compare(key, labels, min_cluster_lines=8, min_purity=0.5):
    lines,_=load_lines(key)
    cl=collections.defaultdict(collections.Counter)
    for l,c in zip(lines,labels):
        m=norm_name(l['model_spk']) if l['model_spk'] not in('','?') else None
        if c is not None and m: cl[c][m]+=1
    info={}
    for c,v in cl.items():
        tot=sum(v.values()); m,k=v.most_common(1)[0]
        info[c]={'lines':tot,'major':m,'purity':k/tot}
    dis=[]
    for l,c in zip(lines,labels):
        m=norm_name(l['model_spk']) if l['model_spk'] not in('','?') else None
        if c is None or not m or c not in info: continue
        i=info[c]
        if i['lines']>=min_cluster_lines and i['purity']>=min_purity and i['major']!=m:
            dis.append({**l,'cluster':c,'cluster_major':i['major'],'cluster_purity':round(i['purity'],2),'cluster_lines':i['lines']})
    big=[c for c,i in info.items() if i['lines']>=min_cluster_lines]
    cov=sum(info[c]['lines'] for c in big); pur=sum(info[c]['lines']*info[c]['purity'] for c in big)/max(cov,1)
    return dis, {'clusters':len(set(c for c in labels if c is not None)),'big':len(big),'compared_lines':cov,'purity':round(pur,3),'disagree':len(dis)}, info

if __name__=='__main__':
    for key in ('22496','17992','4588'):
        lines,_=load_lines(key)
        named=collections.Counter(norm_name(l['model_spk']) for l in lines if l['model_spk'] not in('','?'))
        print(key,'lines',len(lines),'named>=3:',sum(1 for v in named.values() if v>=3))
        for thr in (0.5,0.6):
            lab,_,ok=line_labels(key,thr)
            d,s,_=compare(key,lab); print('  camplus-line thr',thr,'unembedded',len(lines)-sum(1 for x in lab if x is not None),s)
        lab=pyannote_labels(key); d,s,_=compare(key,lab); print('  pyannote-gpu', 'unassigned',sum(1 for x in lab if x is None),s)
