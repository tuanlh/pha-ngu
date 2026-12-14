import sys, time, json, torch, soundfile as sf, numpy as np
from pyannote.audio import Pipeline
wav, out, dev = sys.argv[1], sys.argv[2], sys.argv[3]
t=time.time()
pipe = Pipeline.from_pretrained('pyannote/speaker-diarization-community-1')
pipe.to(torch.device(dev))
print('load', round(time.time()-t,1), flush=True)
x, sr = sf.read(wav, dtype='float32')
assert sr==16000
wf = torch.from_numpy(x).unsqueeze(0)
if dev=='cuda': torch.cuda.reset_peak_memory_stats()
t=time.time()
r = pipe({'waveform': wf, 'sample_rate': sr})
dt=time.time()-t
peak = torch.cuda.max_memory_allocated()/2**20 if dev=='cuda' else None
print('run', round(dt,1), 'sec for', round(len(x)/sr), 's audio; peak MiB', peak, flush=True)
def segs(ann):
    return [{'start':round(s.start,3),'end':round(s.end,3),'spk':str(l)} for s,_,l in ann.itertracks(yield_label=True)]
res = {'model':'pyannote/speaker-diarization-community-1','device':dev,'seconds':dt,'audio_s':len(x)/sr,'peak_mib':peak,
       'diarization': segs(r.speaker_diarization),
       'exclusive': segs(r.exclusive_speaker_diarization) if hasattr(r,'exclusive_speaker_diarization') else None}
json.dump(res, open(out,'w'), ensure_ascii=False)
print('speakers', len(set(s['spk'] for s in res['diarization'])), 'segs', len(res['diarization']))
