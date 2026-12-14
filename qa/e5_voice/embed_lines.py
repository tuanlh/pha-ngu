import sys, time, json, numpy as np, soundfile as sf, torch
from modelscope.pipelines import pipeline
from jobs import load_lines
keys = sys.argv[1:]
sv = pipeline(task='speaker-verification', model='damo/speech_campplus_sv_zh-cn_16k-common')
for k in keys:
    x, sr = sf.read(f'audio/{k}.wav', dtype='float32'); assert sr==16000
    lines,_ = load_lines(k)
    embs=np.zeros((len(lines),192),dtype=np.float32); ok=np.zeros(len(lines),bool)
    t=time.time()
    for i,l in enumerate(lines):
        a,b=int(l['start_ms']*16),int(l['end_ms']*16)
        seg=x[a:b]
        if len(seg)<16000*0.8: continue
        e=sv([seg],output_emb=True)['embs']
        if e.shape==(1,192): embs[i]=e[0]; ok[i]=True
    dt=time.time()-t
    np.savez(f'out/{k}.campplus-lines.npz',embs=embs,ok=ok,seconds=dt)
    print(k,'lines',len(lines),'embedded',int(ok.sum()),'sec',round(dt,1),flush=True)
