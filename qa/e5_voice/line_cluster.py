import numpy as np, json, sys, collections
from sklearn.cluster import AgglomerativeClustering
from jobs import load_lines
from analyze import norm_name
def cluster(key, thr, link='average'):
    z=np.load(f'out/{key}.campplus-lines.npz'); E=z['embs']; ok=z['ok']
    En=E/np.maximum(np.linalg.norm(E,axis=1,keepdims=True),1e-9)
    idx=np.where(ok)[0]
    ac=AgglomerativeClustering(n_clusters=None,distance_threshold=thr,metric='cosine',linkage=link).fit(En[idx])
    lab=np.full(len(E),-1); lab[idx]=ac.labels_
    return lab,En,ok
if __name__=='__main__':
    key=sys.argv[1]
    lines,_=load_lines(key)
    lab0,En,ok=cluster(key,0.5)
    if key=='22496':
        g=[32,33,34,35,36,37]  # 0-based idx of lines 33..38
        S=En[g]@En[g].T
        print(np.round(S,2)); print('ok',ok[g])
    for thr in (0.4,0.5,0.6,0.7,0.8):
        lab,_,_=cluster(key,thr)
        cl=collections.defaultdict(collections.Counter)
        for l,c in zip(lines,lab):
            m=norm_name(l['model_spk']) if l['model_spk'] not in('','?') else None
            if c>=0 and m: cl[c][m]+=1
        big=[c for c,v in cl.items() if sum(v.values())>=8]
        tot=sum(sum(cl[c].values()) for c in big); pur=sum(cl[c].most_common(1)[0][1] for c in big)
        print(thr,'clusters',len(set(lab))-1,'big',len(big),'covered lines',tot,'purity',round(pur/max(tot,1),3),
              'g:',[int(lab[i]) for i in range(32,38)] if key=='22496' else '')
