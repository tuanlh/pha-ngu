import sys, time, json, os, torch
from modelscope import snapshot_download
from modelscope.pipelines import pipeline
from modelscope.utils.constant import Tasks
wav, out = sys.argv[1], sys.argv[2]
t=time.time()
local = snapshot_download('iic/speech_campplus_speaker-diarization_common', allow_patterns=['*.json','*.yaml','config*'], local_dir=os.path.abspath('models/campplus-diar'))
print('cfg', local, flush=True)
p = pipeline(task='speaker-diarization', model=local)
print('load', round(time.time()-t,1), flush=True)
if torch.cuda.is_available(): torch.cuda.reset_peak_memory_stats()
t=time.time()
r = p(wav)
dt=time.time()-t
peak = torch.cuda.max_memory_allocated()/2**20 if torch.cuda.is_available() else None
print('run', round(dt,1), 'peakMiB', peak, flush=True)
json.dump({'result':r,'seconds':dt,'peak_mib':peak}, open(out,'w'), ensure_ascii=False, default=str)
print(str(r)[:600])
