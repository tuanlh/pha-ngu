"""Speaker gender classification (male/female) on CUDA using Common-Voice-Geneder-Detection."""

from agy_timing import model_device, span
from common import GENDER_FILES, GENDER_MODEL, GENDER_REVISION, progress, require_cuda, snapshot


SAMPLE_RATE = 16000
MIN_SAMPLES = 6400
MAX_SAMPLES = SAMPLE_RATE * 15
DEFAULT_BATCH_SIZE = 16


def slice_audio(audio_16k, start_ms, end_ms):
    """Extract a 16 kHz mono float32 clip, padded to >=0.4s and truncated to <=15s."""
    import numpy as np

    start_sample = max(0, round(start_ms * SAMPLE_RATE / 1000))
    end_sample = min(len(audio_16k), max(start_sample, round(end_ms * SAMPLE_RATE / 1000)))
    clip = np.asarray(audio_16k[start_sample:end_sample], dtype=np.float32)
    if clip.ndim > 1:
        clip = clip.mean(axis=1)
    if len(clip) > MAX_SAMPLES:
        clip = clip[:MAX_SAMPLES]
    if len(clip) < MIN_SAMPLES:
        clip = np.pad(clip, (0, MIN_SAMPLES - len(clip)), mode="constant")
    return clip


def normalize_gender(label):
    return "female" if str(label).strip().lower() == "female" else "male"


def classify_lines(lines, audio_16k, batch_size=DEFAULT_BATCH_SIZE, progress_start=0.0, progress_end=1.0):
    """Classify each ASR line as male or female on CUDA and return enriched line dicts."""
    if not lines:
        return []

    torch = require_cuda()
    from transformers import AutoFeatureExtractor, AutoModelForAudioClassification

    progress(progress_start, "Đang nạp mô hình phân biệt giọng Nam/Nữ trên GPU.")
    with span("asr_gender_model_load"):
        directory = snapshot(GENDER_MODEL, GENDER_REVISION, GENDER_FILES)
        extractor = AutoFeatureExtractor.from_pretrained(directory, local_files_only=True)
        model = AutoModelForAudioClassification.from_pretrained(directory, local_files_only=True).to("cuda").eval()
    model_device("asr_gender_model_device", model)
    id2label = getattr(model.config, "id2label", {0: "female", 1: "male"})

    classified = []
    total = len(lines)
    try:
        with torch.inference_mode():
            for start in range(0, total, batch_size):
                batch = lines[start:start + batch_size]
                clips = [slice_audio(audio_16k, line["start_ms"], line["end_ms"]) for line in batch]
                inputs = extractor(clips, sampling_rate=SAMPLE_RATE, return_tensors="pt", padding=True)
                inputs = {key: value.to("cuda") for key, value in inputs.items()}
                logits = model(**inputs).logits
                probs = torch.softmax(logits.float(), dim=-1)
                confidences, indices = probs.max(dim=-1)
                for line, conf, idx in zip(batch, confidences.tolist(), indices.tolist(), strict=True):
                    raw_label = id2label.get(idx, id2label.get(str(idx), "male"))
                    classified.append({
                        **line,
                        "gender": normalize_gender(raw_label),
                        "gender_confidence": round(float(conf), 3),
                    })
                done = len(classified)
                fraction = progress_start + (progress_end - progress_start) * (done / total)
                progress(min(0.99, fraction), f"Đã phân biệt giọng Nam/Nữ {done}/{total} đoạn thoại.")
            # At 2 fps, the caption boundary can be half a frame early. Only
            # reconsider an uncertain original label with a confident shifted sample.
            candidates = [i for i, row in enumerate(classified)
                          if row.get("subtitle_primary") == "ocr" and row["gender_confidence"] < 0.82]
            for start in range(0, len(candidates), batch_size):
                indices = candidates[start:start + batch_size]
                clips = [slice_audio(audio_16k, classified[i]["start_ms"] + 250,
                                     classified[i]["end_ms"] + 250) for i in indices]
                inputs = extractor(clips, sampling_rate=SAMPLE_RATE, return_tensors="pt", padding=True)
                logits = model(**{key: value.to("cuda") for key, value in inputs.items()}).logits
                scores, labels = logits.float().softmax(-1).max(-1)
                for i, score, label in zip(indices, scores.tolist(), labels.tolist(), strict=True):
                    if score >= 0.90:
                        row = classified[i]
                        row["gender_initial"] = row["gender"]
                        row["gender"] = normalize_gender(id2label.get(label, id2label.get(str(label))))
                        row["gender_confidence"] = round(score, 3)
    finally:
        del model
        torch.cuda.empty_cache()

    return classified
