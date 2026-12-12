import json, os
W = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
JOBS = {
 '22496':'00000000000001796953328436292500-22496',
 '17992':'00000000000001796954467018072100-17992',
 '4588': '00000000000001796955409011287100-4588',
 '13300':'00000000000001796955389006672100-13300',
 '21372':'00000000000001796955429016340700-21372',
 '28452':'00000000000001796960605626538700-28452',
 '12452':'00000000000001796960981567278800-12452',
 '16736':'00000000000001796960538358333200-16736',
 '21052':'00000000000001796967371693342700-21052',
}
LIMIT_MS = 1_800_000
def load_lines(k):
    d = os.path.join(W, JOBS[k])
    f = 'translation.json.pre-speaker-fix' if os.path.exists(os.path.join(d,'translation.json.pre-speaker-fix')) else 'translation.json'
    t = json.load(open(os.path.join(d,f), encoding='utf-8'))
    out=[]
    for i,l in enumerate(t):
        if l['end_ms']>LIMIT_MS: break
        sg = l.get('speaker_guess') or ''
        spk = sg.split('>')[0] if '>' in sg else ''
        out.append({'idx':i+1,'start_ms':l['start_ms'],'end_ms':l['end_ms'],'zh':l.get('zh_punctuated') or l['zh'],'vi':l.get('vi',''),'gender':l.get('gender'),'model_spk':spk,'model_pair':sg})
    return out, f
