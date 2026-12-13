"""Build the offline listening page for the E5 voice flags (human ground truth).

Run from work/e5-diarization (needs out/<job>.campplus-lines.npz and ffmpeg):
    python make_listen_page.py 22496
Writes listen/<job>.html with listen/clips/<job>-NN.mp4 and, apart from the page,
sheets-key/listen-<job>-key.json (flag type and model labels, never shown to the listener).
"""
import json, os, random, subprocess, sys
from jobs import JOBS, W

PAD_BEFORE, PAD_AFTER = 4.0, 3.0

PAGE = r"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Nghe thử: cùng người nói hay khác? (__JOB__)</title>
<style>
:root{--bg:#f5f5f2;--card:#fff;--ink:#1d1d1f;--mut:#6b6b70;--line:#d9d9d4;--acc:#1f6feb}
@media (prefers-color-scheme:dark){:root{--bg:#141416;--card:#1e1e21;--ink:#eee;--mut:#a0a0a8;--line:#35353b;--acc:#6ea8ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 "Segoe UI",system-ui,sans-serif}
main{max-width:860px;margin:0 auto;padding:16px}
h1{font-size:20px;margin:4px 0}.mut{color:var(--mut);font-size:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px;margin-top:12px}
video{width:100%;max-height:46vh;background:#000;border-radius:8px}
button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:8px 14px;cursor:pointer}
button:hover{border-color:var(--acc)}
.row{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
.ans button{flex:1;min-width:150px;padding:12px;font-weight:600}
.ans button.on{background:var(--acc);border-color:var(--acc);color:#fff}
.zh{font-size:20px;margin:6px 0}.zh span{display:inline-block;min-width:44px;color:var(--mut);font-size:14px}
.vi{color:var(--mut);font-size:15px;margin:-4px 0 6px 48px}
textarea,input[type=text]{width:100%;font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:8px}
#grid{display:flex;flex-wrap:wrap;gap:4px}#grid button{width:38px;padding:4px 0;font-size:13px}
#grid button.done{background:var(--acc);border-color:var(--acc);color:#fff}#grid button.cur{outline:3px solid var(--ink)}
</style></head><body><main>
<h1>Hai câu liền nhau: cùng một người nói hay khác người?</h1>
<div class="mut">Phim __FILM__. Nghe (và nhìn hình) <b>câu 1</b> rồi <b>câu 2</b>, chọn một đáp án. Không chắc thì chọn "Không rõ". Phím tắt: <b>Space</b> nghe cả hai câu, <b>1</b> cùng, <b>2</b> khác, <b>3</b> không rõ, <b>← →</b> đổi cặp. Đáp án được tự lưu trong trình duyệt.</div>
<div class="card">
  <div><b id="title"></b> <span class="mut" id="time"></span></div>
  <video id="v" preload="auto" playsinline></video>
  <div class="row">
    <button data-play="both">▶ Cả hai câu</button><button data-play="1">▶ Chỉ câu 1</button>
    <button data-play="2">▶ Chỉ câu 2</button><button data-play="wide">▶ Cả đoạn (rộng hơn)</button>
    <button id="slow">Tốc độ: 1×</button>
  </div>
  <div class="zh"><span>Câu 1</span> <b id="zh1"></b></div><div class="vi" id="vi1" hidden></div>
  <div class="zh"><span>Câu 2</span> <b id="zh2"></b></div><div class="vi" id="vi2" hidden></div>
  <label class="mut"><input type="checkbox" id="showvi"> Hiện bản dịch (xưng hô trong bản dịch có thể sai, hãy dựa vào tiếng và hình)</label>
  <div class="row ans"><button data-a="C">Cùng người (1)</button><button data-a="K">Khác người (2)</button><button data-a="?">Không rõ (3)</button></div>
  <div class="row"><input type="text" id="note" placeholder="Ghi chú (không bắt buộc), ví dụ: câu 2 là Hồ đường chủ"></div>
  <div class="row"><button id="prev">← Cặp trước</button><button id="next">Cặp sau →</button><button id="todo">Tới cặp chưa trả lời</button></div>
</div>
<div class="card"><div class="mut" id="count"></div><div id="grid"></div></div>
<div class="card">
  <div class="row" style="margin-top:0"><button id="make"><b>Tạo báo cáo</b></button><button id="copy">Sao chép</button><button id="down">Tải file .txt</button><span class="mut" id="msg"></span></div>
  <div class="row"><textarea id="report" rows="10" readonly placeholder="Bấm “Tạo báo cáo”, rồi dán nội dung này vào khung chat."></textarea></div>
</div>
</main>
<script>
const JOB="__JOB__", ITEMS=__ITEMS__, KEY="e5-listen-"+JOB;
let S={}; try{S=JSON.parse(localStorage.getItem(KEY))||{}}catch(e){}
S.a=S.a||{}; S.n=S.n||{};
const $=id=>document.getElementById(id), v=$("v");
let cur=0, stopAt=null, rate=1;
const save=()=>{try{localStorage.setItem(KEY,JSON.stringify(S))}catch(e){}};
const mmss=s=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
function tick(){ if(stopAt!==null && v.currentTime>=stopAt){v.pause();stopAt=null} requestAnimationFrame(tick) }
function play(kind){
  const it=ITEMS[cur];
  const r={both:[it.s1-0.1,it.e2+0.2],"1":[it.s1-0.05,it.e1+0.05],"2":[it.s2-0.05,it.e2+0.15],wide:[0,null]}[kind];
  stopAt=null; v.playbackRate=rate;
  const go=()=>{v.currentTime=Math.max(0,r[0]); stopAt=r[1]; v.play()};
  v.readyState>=1?go():v.addEventListener("loadedmetadata",go,{once:true});
}
function show(i){
  cur=(i+ITEMS.length)%ITEMS.length; const it=ITEMS[cur];
  stopAt=null; v.src=it.clip; v.addEventListener("loadedmetadata",()=>{v.currentTime=it.s1},{once:true});
  $("title").textContent="Cặp "+(cur+1)+" / "+ITEMS.length; $("time").textContent="phút "+mmss(it.t);
  $("zh1").textContent=it.zh1; $("zh2").textContent=it.zh2; $("vi1").textContent=it.vi1; $("vi2").textContent=it.vi2;
  $("note").value=S.n[it.id]||"";
  paint();
}
function paint(){
  const it=ITEMS[cur];
  document.querySelectorAll("[data-a]").forEach(b=>b.classList.toggle("on",S.a[it.id]===b.dataset.a));
  const done=ITEMS.filter(x=>S.a[x.id]).length; $("count").textContent="Đã trả lời "+done+" / "+ITEMS.length;
  [...$("grid").children].forEach((b,i)=>{b.classList.toggle("done",!!S.a[ITEMS[i].id]);b.classList.toggle("cur",i===cur)});
}
function answer(a){ const it=ITEMS[cur]; S.a[it.id]=a; save(); paint(); }
function report(){
  const done=ITEMS.filter(x=>S.a[x.id]).length;
  const rows=ITEMS.map(x=>x.id+"["+x.lines+"]="+(S.a[x.id]||"-"));
  const notes=ITEMS.filter(x=>(S.n[x.id]||"").trim()).map(x=>"ghi chú "+x.id+": "+S.n[x.id].trim().replace(/\s+/g," "));
  $("report").value=["E5-NGHE "+JOB+" v1 (C=cùng người, K=khác người, ?=không rõ, -=chưa trả lời)","đã trả lời "+done+"/"+ITEMS.length,rows.join("; "),...notes].join("\n");
}
ITEMS.forEach((x,i)=>{const b=document.createElement("button");b.textContent=i+1;b.onclick=()=>show(i);$("grid").appendChild(b)});
document.querySelectorAll("[data-play]").forEach(b=>b.onclick=()=>{b.blur();play(b.dataset.play)});
document.querySelectorAll("[data-a]").forEach(b=>b.onclick=()=>{b.blur();answer(b.dataset.a)});
$("slow").onclick=e=>{rate=rate===1?0.75:1;v.playbackRate=rate;e.target.textContent="Tốc độ: "+rate+"×";e.target.blur()};
$("showvi").onchange=e=>{$("vi1").hidden=$("vi2").hidden=!e.target.checked;e.target.blur()};
$("note").oninput=e=>{S.n[ITEMS[cur].id]=e.target.value;save()};
$("prev").onclick=()=>show(cur-1); $("next").onclick=()=>show(cur+1);
$("todo").onclick=()=>{for(let k=1;k<=ITEMS.length;k++){const i=(cur+k)%ITEMS.length;if(!S.a[ITEMS[i].id]){show(i);return}}};
$("make").onclick=()=>{report();$("msg").textContent="Đã tạo, bấm Sao chép rồi dán vào chat."};
$("copy").onclick=()=>{report();const t=$("report");t.select();
  const ok=()=>$("msg").textContent="Đã sao chép.";
  const old=()=>{document.execCommand("copy")?ok():$("msg").textContent="Hãy bấm Ctrl+C để sao chép."};
  navigator.clipboard?navigator.clipboard.writeText(t.value).then(ok,old):old()};
$("down").onclick=()=>{report();const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([$("report").value],{type:"text/plain"}));a.download="e5-nghe-"+JOB+".txt";a.click()};
document.addEventListener("keydown",e=>{
  if(e.target.tagName==="INPUT"&&e.target.type==="text"||e.ctrlKey||e.metaKey||e.altKey)return;
  if(e.key===" "){e.preventDefault();play("both")} else if(e.key==="1")answer("C"); else if(e.key==="2")answer("K");
  else if(e.key==="3")answer("?"); else if(e.key==="ArrowLeft"){e.preventDefault();show(cur-1)} else if(e.key==="ArrowRight"){e.preventDefault();show(cur+1)}
});
tick(); show(0);
</script></body></html>
"""


def main(job):
    from pairs import pair_table  # needs the job's pyannote labels
    rows, lines = pair_table(job)
    by = {l['idx']: l for l in lines}
    rng = random.Random(4242)
    flagged = [r for r in rows if r['type']]
    same = [r for r in rows if not r['type'] and r['same_model'] and r['sim'] >= 0.7]
    diff = [r for r in rows if not r['type'] and not r['same_model'] and r['sim'] <= 0.2]
    items = flagged + rng.sample(same, min(4, len(same))) + rng.sample(diff, min(4, len(diff)))
    rng.shuffle(items)
    build(job, '298–327', items, by, lambda r, a, b: {
        'type': r['type'] or 'control', 'voice_sim': r['sim'], 'model_says_same': r['same_model'],
        'model_labels': [a['model_spk'], b['model_spk']], 'pyannote_same': r['py_same']})


def build(job, film, items, by, describe):
    """The page, its clips and (apart from it) the key, for `items`: rows whose 'i' is the second line of a pair.

    `by` maps a line number to the line; `describe(row, first, second)` is what the key records about a pair."""
    source = json.load(open(os.path.join(W, JOBS[job], 'job.json'), encoding='utf-8'))['source']
    source = source.removeprefix('\\\\?\\')
    os.makedirs('listen/clips', exist_ok=True)
    os.makedirs('sheets-key', exist_ok=True)
    page, key = [], []
    for n, r in enumerate(items, 1):
        a, b = by[r['i'] - 1], by[r['i']]
        start = max(0.0, a['start_ms'] / 1000 - PAD_BEFORE)
        end = b['end_ms'] / 1000 + PAD_AFTER
        clip = f'clips/{job}-{n:02d}.mp4'
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-ss', f'{start:.3f}', '-i', source, '-t', f'{end - start:.3f}',
                        '-vf', 'scale=-2:480', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '28', '-pix_fmt', 'yuv420p',
                        '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', f'listen/{clip}'], check=True)
        rel = lambda ms: round(ms / 1000 - start, 3)
        page.append({'id': n, 'lines': f"{a['idx']}-{b['idx']}", 'clip': clip, 't': a['start_ms'] / 1000,
                     's1': rel(a['start_ms']), 'e1': rel(a['end_ms']), 's2': rel(b['start_ms']), 'e2': rel(b['end_ms']),
                     'zh1': a['zh'], 'zh2': b['zh'], 'vi1': a['vi'], 'vi2': b['vi']})
        key.append({'item': n, 'pair': [a['idx'], b['idx']], **describe(r, a, b)})
    data = json.dumps(page, ensure_ascii=False).replace('</', '<\\/')
    with open(f'listen/{job}.html', 'w', encoding='utf-8') as f:
        f.write(PAGE.replace('__JOB__', job).replace('__FILM__', film).replace('__ITEMS__', data))
    with open(f'sheets-key/listen-{job}-key.json', 'w', encoding='utf-8') as f:
        json.dump(key, f, ensure_ascii=False, indent=1)
    kinds = {}
    for k in key:
        kinds[k['type']] = kinds.get(k['type'], 0) + 1
    print('items', len(page), kinds, os.path.abspath(f'listen/{job}.html'))


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '22496')
