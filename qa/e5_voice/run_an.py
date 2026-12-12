import json, sys, collections, re
from analyze import analyze
key, kind, path = sys.argv[1:4]
d=json.load(open(path,encoding='utf-8'))
if kind=='campplus':
    r=d['result']['text'] if isinstance(d['result'],dict) else d['result']
    segs=[{'start':a,'end':b,'spk':f'S{c}'} for a,b,c in r] if not isinstance(d['result'],str) else None
    if segs is None:
        import ast
        r=ast.literal_eval(re.sub(r'np\.int64\((\d+)\)',r'\1',d['result']))
else:
    segs=d['exclusive'] or d['diarization']
print(kind,key,'spk',len(set(s['spk'] for s in segs)),'segs',len(segs),'sec',d.get('seconds'))
A,cl,ms,dis,st=analyze(key,segs)
print(st)
for c,v in sorted(cl.items(),key=lambda kv:-kv[1]['lines']): print(' cluster',c,v)
for m,v in sorted(ms.items(),key=lambda kv:-kv[1]['lines'])[:8]: print(' model',m,v)
for a in A:
    if 34<=a['idx']<=38 or a['idx']==33: print(a['idx'],a['start_ms'],a['model_spk'],'->cluster',a['cluster'],round(a['cov'],2),round(a['top_share'],2),a['zh'])
