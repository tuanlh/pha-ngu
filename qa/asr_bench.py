"""Compare Mandarin ASR models on one 5-minute clip, scored against its burned-in subtitles.

  .venv/Scripts/python qa/asr_bench.py prepare          # app VAD chunks + subtitle reference
  <venv>/Scripts/python qa/asr_bench.py run <model>     # one model per process: text, time, peak VRAM
  .venv/Scripts/python qa/asr_bench.py score            # CER table + second-ASR disagreement check

Every model hears exactly the same chunks. Candidate weights, their code and their venvs live under
work/asr-bench/ so the whole experiment can be deleted afterwards. work/asr-bench/truth_fix.json
({"cue index": "text"}) overrides a subtitle cue after the frame was checked by eye.
"""
import json
from pathlib import Path
import subprocess
import sys
import threading
import time
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT / "work" / "asr-bench"
MODELS = BENCH / "models"
CLIP, SECONDS, RATE = "p1t2", 300, 16000
SOURCE = ROOT / "work" / "qa-profiles-30min" / CLIP
LONG_INSERT = 4        # this many extra characters in a row = speech the subtitles do not show
FOLD = str.maketrans("她它地得", "他他的的")   # identical sound, no ASR can tell them apart


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dump(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def prepare():
    sys.path.insert(0, str(ROOT / "backend"))
    import soundfile
    from asr import speech_chunks

    audio, rate = soundfile.read(SOURCE / "asr-input.wav", dtype="float32", frames=SECONDS * RATE)
    assert rate == RATE and audio.ndim == 1
    chunks = speech_chunks(audio, SECONDS * 1000)
    folder = BENCH / "chunks"
    folder.mkdir(parents=True, exist_ok=True)
    for index, (start, end) in enumerate(chunks):
        soundfile.write(folder / f"{index:03d}.wav", audio[start:end], RATE, subtype="PCM_16")
    cues = [c for c in load(SOURCE / "subtitles.json")["cues"] if c["end_ms"] <= SECONDS * 1000]
    dump(BENCH / "ref.json", cues)
    dump(BENCH / "chunks.json", chunks)
    print(f"{len(chunks)} chunks, {sum(e - s for s, e in chunks) / RATE:.1f}s of speech, {len(cues)} cues")


# ---------------------------------------------------------------- model runners
# Each returns (transcribe(list_of_wav_paths) -> list_of_text, batch size, note).

def qwen():
    sys.path.insert(0, str(ROOT / "backend"))
    import torch
    from common import ASR_FILES, ASR_MODEL, ASR_REVISION, snapshot
    from qwen_asr import Qwen3ASRModel

    model = Qwen3ASRModel.from_pretrained(snapshot(ASR_MODEL, ASR_REVISION, ASR_FILES), dtype=torch.bfloat16,
                                          device_map="cuda:0", max_inference_batch_size=16, max_new_tokens=512)

    def run(paths):
        return [r.text for r in model.transcribe(paths, context="", language="Chinese")]
    return run, 16, "bf16"


def whisper():
    import soundfile
    import torch  # noqa: F401  loads the CUDA DLLs ctranslate2 needs
    from faster_whisper import WhisperModel

    model = WhisperModel("large-v3", device="cuda", compute_type="float16", local_files_only=True)

    def run(paths):
        texts = []
        for path in paths:
            audio = soundfile.read(path, dtype="float32")[0]  # the installed PyAV cannot open files
            segments, _ = model.transcribe(audio, language="zh", beam_size=5, condition_on_previous_text=False)
            texts.append("".join(s.text for s in segments))
        return texts
    return run, 1, "float16 beam5"


def firered_aed():
    sys.path.insert(0, str(BENCH / "src" / "FireRedASR2S"))
    from fireredasr2s.fireredasr2.asr import FireRedAsr2, FireRedAsr2Config

    config = FireRedAsr2Config(use_gpu=True, use_half=False, beam_size=3)
    model = FireRedAsr2.from_pretrained("aed", str(MODELS / "FireRedASR2-AED"), config)

    def run(paths):
        return [r["text"] for r in model.transcribe([Path(p).stem for p in paths], paths)]
    return run, 4, "fp32 beam3"


def firered_llm():
    sys.path.insert(0, str(BENCH / "src" / "FireRedASR2S"))
    import torch
    from transformers import BitsAndBytesConfig
    from fireredasr2s.fireredasr2 import asr
    from fireredasr2s.fireredasr2.models import fireredasr_llm

    original = fireredasr_llm.AutoModelForCausalLM.from_pretrained

    def quantized(*args, **kwargs):
        kwargs.update(quantization_config=BitsAndBytesConfig(load_in_8bit=True), device_map={"": 0},
                      attn_implementation="sdpa")
        return original(*args, **kwargs)

    fireredasr_llm.AutoModelForCausalLM.from_pretrained = quantized
    folder = MODELS / "FireRedASR2-LLM"
    net, tokenizer = asr.load_firered_llm_model_and_tokenizer(
        str(folder / "model.pth.tar"), str(folder / "asr_encoder.pth.tar"), str(folder / "Qwen2-7B-Instruct"))
    for name, child in net.named_children():
        if name != "llm":
            child.to(device="cuda", dtype=torch.bfloat16)
    net.eval()
    model = object.__new__(asr.FireRedAsr2)
    model.asr_type, model.model, model.tokenizer, model.elm = "llm", net, tokenizer, None
    model.feat_extractor = asr.ASRFeatExtractor(str(folder / "cmvn.ark"))
    model.config = asr.FireRedAsr2Config(use_gpu=True, use_half=True, beam_size=3)

    def run(paths):
        return [r["text"] for r in model.transcribe([Path(p).stem for p in paths], paths)]
    return run, 4, "LLM int8 beam3"


def funasr_model(name, **options):
    from funasr import AutoModel

    model = AutoModel(model=str(MODELS / name), device="cuda:0", disable_update=True, disable_pbar=True)

    def run(paths):
        return [r["text"] for r in model.generate(input=paths, **options)]
    return run


def sensevoice():
    run = funasr_model("SenseVoiceSmall", language="zh", use_itn=False, batch_size=16)
    from funasr.utils.postprocess_utils import rich_transcription_postprocess

    def clean(paths):
        import re
        return [re.sub(r"<\|[^|]*\|>", "", t) for t in run(paths)]
    del rich_transcription_postprocess
    return clean, 16, "fp32"


def paraformer():
    return funasr_model("paraformer-zh", batch_size=16), 16, "fp32"


def funasr_nano():
    run = funasr_model("Fun-ASR-Nano-2512", language="中文", itn=False, batch_size=1)
    return (lambda paths: [run([p])[0] for p in paths]), 1, "bf16 LLM"


def glm():
    import soundfile
    import torch
    from transformers import AutoProcessor, GlmAsrForConditionalGeneration

    folder = str(MODELS / "GLM-ASR-Nano-2512")
    processor = AutoProcessor.from_pretrained(folder)
    model = GlmAsrForConditionalGeneration.from_pretrained(folder, dtype=torch.bfloat16,
                                                           device_map="cuda:0").eval()

    def run(paths):
        inputs = processor.apply_transcription_request([soundfile.read(p, dtype="float32")[0] for p in paths])
        inputs = inputs.to(model.device, dtype=model.dtype)
        with torch.inference_mode():
            out = model.generate(**inputs, do_sample=False, max_new_tokens=500)
        return processor.batch_decode(out[:, inputs.input_ids.shape[1]:], skip_special_tokens=True)
    return run, 8, "bf16"


def ming():
    import soundfile
    import torch
    from transformers import AutoModelForCausalLM, AutoProcessor, BitsAndBytesConfig

    folder = MODELS / "Ming-3.0-asr-tiny"
    sys.path.insert(0, str(folder))
    from asr_request import decode_transcript, prepare_asr_request

    processor = AutoProcessor.from_pretrained(str(folder), trust_remote_code=True)
    model = AutoModelForCausalLM.from_pretrained(
        str(folder), trust_remote_code=True, dtype=torch.bfloat16, device_map={"": 0}, attn_implementation="sdpa",
        # only the MoE experts are quantised: int8 on the audio encoder / attention gives gibberish
        quantization_config=BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=[
            "lm_head", "model.audio", "linear_proj", "linear_proj_audio", "attention", "mlp.gate"])).eval()
    eos = model.config.text_config.eos_token_id

    def run(paths):
        texts = []
        for path in paths:
            wave, rate = soundfile.read(path, dtype="float32", always_2d=True)
            inputs = prepare_asr_request(processor, (wave.T, rate), language_hint="zh").to(model.device)
            inputs = {k: v.to(torch.bfloat16) if v.is_floating_point() else v for k, v in inputs.items()}
            with torch.inference_mode():
                out = model.generate(**inputs, max_new_tokens=256, do_sample=False, eos_token_id=eos,
                                     pad_token_id=eos, no_repeat_ngram_size=10)
            texts.append(decode_transcript(processor.tokenizer, out[0, inputs["input_ids"].shape[1]:].tolist()))
        return texts
    return run, 1, "int8"


def flash_attn_stand_in():
    """MiMo's audio tokenizer imports flash-attn (Linux only); same maths with torch SDPA."""
    import importlib.machinery
    import types
    import torch

    def flash_attn_varlen_func(q, k, v, cu_q, cu_k, max_q, max_k, causal=False, window_size=(-1, -1), **_):
        left, right = window_size
        out = []
        for start, end in zip(cu_q[:-1].tolist(), cu_q[1:].tolist()):
            heads = [t[start:end].transpose(0, 1)[None] for t in (q, k, v)]
            offset = torch.arange(end - start, device=q.device)
            offset = offset[None, :] - offset[:, None]          # key position - query position
            allowed = torch.ones_like(offset, dtype=torch.bool)
            if left >= 0:
                allowed &= offset >= -left
            if right >= 0:
                allowed &= offset <= right
            if causal:
                allowed &= offset <= 0
            mixed = torch.nn.functional.scaled_dot_product_attention(*heads, attn_mask=allowed)
            out.append(mixed[0].transpose(0, 1))
        return torch.cat(out)

    module = types.ModuleType("flash_attn")
    module.__spec__ = importlib.machinery.ModuleSpec("flash_attn", None)  # transformers probes for it
    module.flash_attn_varlen_func = flash_attn_varlen_func
    sys.modules["flash_attn"] = module


def mimo():
    flash_attn_stand_in()
    sys.path.insert(0, str(BENCH / "src" / "MiMo-V2.5-ASR"))
    from transformers import BitsAndBytesConfig
    from src.mimo_audio import mimo_audio

    original = mimo_audio.MiMoAudioForCausalLM.from_pretrained

    def quantized(*args, **kwargs):
        kwargs["quantization_config"] = BitsAndBytesConfig(load_in_8bit=True, llm_int8_skip_modules=["lm_head"])
        return original(*args, **kwargs)

    mimo_audio.MiMoAudioForCausalLM.from_pretrained = quantized

    def read_wav(path, *args, **kwargs):  # torchaudio.load needs torchcodec + FFmpeg DLLs
        import soundfile
        import torch
        audio, rate = soundfile.read(path, dtype="float32", always_2d=True)
        return torch.from_numpy(audio.T), rate

    mimo_audio.torchaudio.load = read_wav
    model =mimo_audio.MimoAudio(str(MODELS / "MiMo-V2.5-ASR"), str(MODELS / "MiMo-Audio-Tokenizer"))

    def run(paths):
        return [model.asr_sft(p, audio_tag="<chinese>") for p in paths]
    return run, 1, "int8"


RUNNERS = {"qwen3-asr-1.7b": qwen, "firered2-aed": firered_aed, "firered2-llm": firered_llm,
           "ming3-asr-tiny": ming, "mimo-v2.5-asr": mimo, "glm-asr-nano": glm, "funasr-nano": funasr_nano,
           "sensevoice-small": sensevoice, "paraformer-zh": paraformer, "whisper-large-v3": whisper}


def gpu_used_mib():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=20)
    return int(out.stdout.split()[0])


def run_model(name):
    idle = gpu_used_mib()
    peak, stop = [idle], threading.Event()

    def watch():
        while not stop.wait(0.25):
            peak[0] = max(peak[0], gpu_used_mib())

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    paths = [str(p) for p in sorted((BENCH / "chunks").glob("*.wav"))]
    began = time.perf_counter()
    transcribe, batch, note = RUNNERS[name]()
    loaded = time.perf_counter()
    texts = []
    for start in range(0, len(paths), batch):
        texts.extend(transcribe(paths[start:start + batch]))
    finished = time.perf_counter()
    stop.set()
    watcher.join()
    assert len(texts) == len(paths), f"{len(texts)} texts for {len(paths)} chunks"
    result = {"model": name, "note": note, "batch": batch, "load_s": round(loaded - began, 1),
              "infer_s": round(finished - loaded, 1), "vram_gb": round((peak[0] - idle) / 1024, 1), "texts": texts}
    dump(BENCH / "out" / f"{name}.json", result)
    print({k: v for k, v in result.items() if k != "texts"})
    print("".join(texts)[:200])


# ---------------------------------------------------------------- scoring

def align(ref, hyp):
    """Levenshtein path as (op, ref index or None, hyp index or None); op is = S D I."""
    rows = [list(range(len(hyp) + 1))]
    for i, a in enumerate(ref, 1):
        prev, row = rows[-1], [i]
        for j, b in enumerate(hyp, 1):
            row.append(min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a != b)))
        rows.append(row)
    path, i, j = [], len(ref), len(hyp)
    while i or j:
        if i and j and rows[i][j] == rows[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            path.append(("=" if ref[i - 1] == hyp[j - 1] else "S", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and rows[i][j] == rows[i - 1][j] + 1:
            path.append(("D", i - 1, None))
            i -= 1
        else:
            path.append(("I", None, j - 1))
            j -= 1
    return path[::-1]


def attribute(path, owner):
    """Give every edit an owning cue; mark runs of LONG_INSERT+ insertions as owned by nobody."""
    out, k, last = [], 0, None
    while k < len(path):
        op, i, j = path[k]
        if op != "I":
            last = owner[i]
            out.append((op, i, j, last))
            k += 1
            continue
        end = k
        while end < len(path) and path[end][0] == "I":
            end += 1
        if end - k >= LONG_INSERT:
            who = None
        else:
            who = last if last is not None else next((owner[p[1]] for p in path[end:] if p[1] is not None), None)
        out.extend(("I", None, path[n][2], who) for n in range(k, end))
        k = end
    return out


def normalizer():
    sys.path.insert(0, str(ROOT / "backend"))
    from opencc import OpenCC
    from subtitle_timeline import numbers_to_cn

    t2s = OpenCC("t2s")

    def norm(text):
        text = unicodedata.normalize("NFKC", text or "")
        text = "".join(c for c in text if unicodedata.category(c)[0] in "LN")
        return t2s.convert(numbers_to_cn(text)).lower()
    return norm


def evaluate(truth, hyp):
    """CER of one hypothesis stream against per-cue truth, plus what it said inside each cue."""
    ref = "".join(truth)
    owner = [n for n, text in enumerate(truth) for _ in text]
    counts = {"S": 0, "D": 0, "I": 0, "extra": 0}
    said = [""] * len(truth)
    labels = [None] * len(hyp)
    wrong = set()
    for op, _, j, who in attribute(align(ref, hyp), owner):
        if who is None:
            counts["extra"] += 1
            continue
        if j is not None:
            said[who] += hyp[j]
            labels[j] = who
        if op != "=":
            counts[op] += 1
            wrong.add(who)
    counts["cer"] = (counts["S"] + counts["D"] + counts["I"]) / len(ref)
    return counts, said, wrong, labels


def disagreements(primary, labels, other):
    """Cues of the primary transcript that a second transcript disputes (no reference involved)."""
    flagged = set()
    for op, _, _, who in attribute(align(primary, other), labels):
        if op != "=" and who is not None:
            flagged.add(who)
    return flagged


def detection(flagged, wrong, total):
    caught, false = len(flagged & wrong), len(flagged - wrong)
    return {"flagged": len(flagged), "caught": caught, "errors": len(wrong),
            "recall": caught / len(wrong) if wrong else 0.0,
            "false_alarm_rate": false / (total - len(wrong)) if total > len(wrong) else 0.0,
            "precision": caught / len(flagged) if flagged else 0.0}


def score():
    norm = normalizer()
    cues = load(BENCH / "ref.json")
    fix_path = BENCH / "truth_fix.json"
    fixes = load(fix_path) if fix_path.exists() else {}
    truth = [norm(fixes.get(str(n), c["text"])) for n, c in enumerate(cues)]
    fold = [t.translate(FOLD) for t in truth]
    runs = {p.stem: load(p) for p in sorted((BENCH / "out").glob("*.json")) if p.stem in RUNNERS}
    table, details = {}, {}
    for name, run in runs.items():
        hyp = norm("".join(run["texts"]))
        counts, said, wrong, labels = evaluate(fold, hyp.translate(FOLD))
        table[name] = {**counts, "cer_raw": evaluate(truth, hyp)[0]["cer"], "wrong_cues": len(wrong),
                       **{k: run[k] for k in ("infer_s", "load_s", "vram_gb", "batch", "note")}}
        details[name] = {"hyp": hyp.translate(FOLD), "said": said, "wrong": wrong, "labels": labels}
    print(f"{len(cues)} cues, {sum(map(len, truth))} characters, {len(fixes)} checked overrides")
    for name, row in sorted(table.items(), key=lambda p: p[1]["cer"]):
        print(f"{name:18} CER {row['cer']:6.2%}  raw {row['cer_raw']:6.2%}  S{row['S']:3} D{row['D']:3} "
              f"I{row['I']:3} extra{row['extra']:4}  wrong cues {row['wrong_cues']:3}  "
              f"{row['infer_s']:6.1f}s  {row['vram_gb']:5.1f}GB  batch {row['batch']}  {row['note']}")
    second = {}
    primary = details.get("qwen3-asr-1.7b")
    if primary:
        from pypinyin import lazy_pinyin
        flags = {n: disagreements(primary["hyp"], primary["labels"], d["hyp"])
                 for n, d in details.items() if n != "qwen3-asr-1.7b"}
        for name, flagged in flags.items():
            # same check, but ignoring pairs that only differ in spelling of the same syllables
            heard = {n for n in flagged
                     if lazy_pinyin(primary["said"][n]) != lazy_pinyin(details[name]["said"][n])}
            row = detection(flagged, primary["wrong"], len(cues))
            row["syllable"] = detection(heard, primary["wrong"], len(cues))
            row["other_right_when_caught"] = len((flagged & primary["wrong"]) - details[name]["wrong"])
            second[name] = row
            print(f"second={name:18} flags {row['flagged']:3}  catches {row['caught']:2}/{row['errors']}  "
                  f"recall {row['recall']:4.0%}  false alarm {row['false_alarm_rate']:4.0%}  "
                  f"precision {row['precision']:4.0%}  second right on {row['other_right_when_caught']:2}  | "
                  f"syllable: recall {row['syllable']['recall']:4.0%} FA {row['syllable']['false_alarm_rate']:4.0%} "
                  f"precision {row['syllable']['precision']:4.0%}")
    dump(BENCH / "score.json", {"models": table, "second": second, "cues": [
        {"n": n, "start_ms": c["start_ms"], "truth": truth[n],
         "said": {m: d["said"][n] for m, d in details.items()},
         "wrong": sorted(m for m, d in details.items() if n in d["wrong"])} for n, c in enumerate(cues)]})


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "run":
        from telemetry import measured
        with measured(BENCH / "profiles", "asr", sys.argv[2]):
            run_model(sys.argv[2])
    else:
        {"prepare": prepare, "score": score}[sys.argv[1]]()
