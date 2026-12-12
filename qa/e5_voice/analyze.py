import json, sys, collections, random
from jobs import load_lines
from assign import assign

def norm_name(n):
    # Same character written two ways in the model labels (e.g. 张二狗/张二苟): fold the known pair, otherwise keep as is.
    return {'张二苟':'张二狗'}.get(n, n)

def analyze(key, segs, min_cov=0.5, min_share=0.6, min_cluster_lines=8):
    lines,_ = load_lines(key)
    A = assign(lines, segs)
    # lines usable for comparison
    for a in A:
        a['m'] = norm_name(a['model_spk']) if a['model_spk'] not in ('','?') else None
        a['ok'] = a['cluster'] is not None and a['cov']>=min_cov and a['top_share']>=min_share
    n=len(A)
    unassigned = sum(1 for a in A if a['cluster'] is None or a['cov']<min_cov)
    mixed = sum(1 for a in A if a['cluster'] is not None and a['second_share']>=0.25)
    # cluster -> model speaker majority
    cl = collections.defaultdict(collections.Counter)
    for a in A:
        if a['ok'] and a['m']: cl[a['cluster']][a['m']]+=1
    clinfo={}
    for c,cnt in cl.items():
        tot=sum(cnt.values()); m,k=cnt.most_common(1)[0]
        clinfo[c]={'lines':tot,'major':m,'purity':k/tot,'dist':dict(cnt.most_common(4))}
    # model speaker -> cluster majority
    ms = collections.defaultdict(collections.Counter)
    for a in A:
        if a['ok'] and a['m']: ms[a['m']][a['cluster']]+=1
    msinfo={}
    for m,cnt in ms.items():
        tot=sum(cnt.values()); c,k=cnt.most_common(1)[0]
        msinfo[m]={'lines':tot,'major_cluster':c,'purity':k/tot}
    named3 = [m for m,v in msinfo.items() if v['lines']>=3]
    big = [c for c,v in clinfo.items() if v['lines']>=min_cluster_lines]
    # disagreement: line's cluster (big) majority-names someone else AND that name's own majority cluster is this cluster
    dis=[]
    for a in A:
        if not a['ok'] or not a['m']: continue
        c=a['cluster']
        if c not in clinfo or clinfo[c]['lines']<min_cluster_lines: continue
        cm=clinfo[c]['major']
        if cm!=a['m'] and clinfo[c]['purity']>=0.5:
            a['cluster_says']=cm
            a['cluster_purity']=clinfo[c]['purity']
            dis.append(a)
    stats={'key':key,'lines':n,'unassigned':unassigned,'unassigned_pct':round(100*unassigned/n,1),'mixed':mixed,'mixed_pct':round(100*mixed/n,1),
           'clusters':len(set(a['cluster'] for a in A if a['cluster'])),'big_clusters':len(big),'named_speakers_ge3':len(named3),
           'weighted_purity':round(sum(v['major'] and v['lines']*v['purity'] for v in clinfo.values())/max(1,sum(v['lines'] for v in clinfo.values())),3),
           'disagreements':len(dis)}
    return A, clinfo, msinfo, dis, stats
