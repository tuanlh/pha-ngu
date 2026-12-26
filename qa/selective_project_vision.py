"""Collect independent cues and AGY recovery evidence for the selective Vision arm."""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np

from compact_project_trial import MODEL, AgyClient, digest, gate, load, measured, packet, translate, usage, write
import project_bible
import vision_speakers


WIDTH, HEIGHT, FPS = 640, 360, 4
MODELS = {
    "face_detection_yunet_2023mar.onnx": "face_detection_yunet",
    "face_recognition_sface_2021dec.onnx": "face_recognition_sface",
}


def acquire(models):
    models.mkdir(exist_ok=True)
    for name, directory in MODELS.items():
        path = models / name
        if not path.exists():
            url = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/{directory}/{name}"
            subprocess.run(["curl.exe", "--fail", "--location", "--silent", "--show-error", "--output",
                            str(path.with_suffix(".download")), url], check=True)
            path.with_suffix(".download").replace(path)
    return {name: digest(models / name) for name in MODELS}


def face_vectors(image, detector, recognizer):
    _, faces = detector.detect(image)
    return [] if faces is None else [
        recognizer.feature(recognizer.alignCrop(image, face)).reshape(-1) for face in faces
    ]


def gpu_unit(vectors):
    import torch
    return torch.nn.functional.normalize(torch.as_tensor(np.array(vectors), device="cuda", dtype=torch.float32), dim=-1)


def collect(args, lines, root, book):
    import torch
    detector = cv2.FaceDetectorYN.create(str(args.models / next(iter(MODELS))), "", (WIDTH, HEIGHT), 0.83, 0.3, 200)
    recognizer = cv2.FaceRecognizerSF.create(str(args.models / tuple(MODELS)[1]), "")
    portraits = {}
    for person, path, _manual in project_bible.reference_portraits(args.project_dir, book):
        image = cv2.resize(cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR), (WIDTH, HEIGHT))
        features = face_vectors(image, detector, recognizer)
        if len(features) == 1:
            portraits[person["zh"]] = features[0]
    references = gpu_unit(list(portraits.values())) if portraits else None
    frames_dir = root / "samples"
    frames_dir.mkdir()
    targets = defaultdict(set)
    for i, row in enumerate(lines):
        centered = round((row["start_ms"] + row["end_ms"]) * FPS / 2000)
        first = (row["start_ms"] * FPS + 999) // 1000
        last = row["end_ms"] * FPS // 1000
        targets[max(0, centered)].add(i)
        for sample in (centered - 1, centered + 1):
            if first <= sample <= last:
                targets[sample].add(i)
    centers, center_counts, previous = None, [], {}
    shots, local, previous_frame, last_shot = [], defaultdict(list), None, 0
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-threads", "2",
           "-i", str(args.video), "-an", "-filter_threads", "2",
           "-vf", f"fps={FPS},scale={WIDTH}:{HEIGHT}", "-pix_fmt", "bgr24", "-f", "rawvideo", "pipe:1"]
    with (root / "decode.log").open("wb") as err, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=err) as process:
        for k, blob in enumerate(iter(lambda: process.stdout.read(WIDTH * HEIGHT * 3), b"")):
            if len(blob) != WIDTH * HEIGHT * 3:
                raise RuntimeError("Partial sample frame")
            image = np.frombuffer(blob, dtype=np.uint8).reshape((HEIGHT, WIDTH, 3))
            reduced = torch.as_tensor(cv2.resize(image, (40, 23)), device="cuda", dtype=torch.float32) / 255
            if previous_frame is not None and float((reduced - previous_frame).abs().mean()) > 0.19:
                shots.append(k * 1000 // FPS)
                last_shot = k
                previous = {}
            previous_frame = reduced
            if k not in targets:
                continue
            path = frames_dir / f"{k:05d}.jpg"
            path.write_bytes(cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
            features = face_vectors(image, detector, recognizer)
            clusters, names = [], []
            if features:
                for feature in gpu_unit(features):
                    similarity = centers @ feature if centers is not None else None
                    max_score = float(similarity.max()) if similarity is not None else -1
                    cluster = int(similarity.argmax()) if max_score >= 0.63 else len(center_counts)
                    if cluster == len(center_counts):
                        centers = feature[None] if centers is None else torch.cat((centers, feature[None]))
                        center_counts.append(1)
                    else:
                        center_counts[cluster] += 1
                        centers[cluster] = torch.nn.functional.normalize(
                            centers[cluster] * (center_counts[cluster] - 1) + feature, dim=0)
                    clusters.append(cluster)
                    if references is not None:
                        sims = references @ feature
                        if float(sims.max()) >= 0.72:
                            names.append(list(portraits)[int(sims.argmax())])
            tracks = [cluster for cluster in clusters if cluster in previous and k - previous[cluster] <= 3]
            previous.update({cluster: k for cluster in clusters})
            for cue in targets[k]:
                local[cue].append({"sample": k, "shot": last_shot, "clusters": clusters, "tracked": tracks,
                                   "references": names})
        if process.wait():
            raise RuntimeError("FFmpeg selective frame decode failed")
    return shots, {str(i): records for i, records in local.items()}, center_counts, len(portraits)


def embed_voice(args, root):
    env = {**os.environ, "HF_HUB_OFFLINE": "1"}
    subprocess.run([str(args.voice_python), "-X", "utf8", str(Path(__file__).with_name("selective_voice_embeddings.py")),
                    str(args.base / "locked" / "lines.json"), str(args.audio), str(root / "voice.npz")],
                   check=True, env=env)


def call_vision(client, samples, lines, ids, local, bible, duration):
    contents = [{"type": "text", "text": (
        "Nhận diện vai người nói và người nghe theo từng ID. Đọc thoại, giới tính giọng và cảnh. "
        "Không gán người trên hình là người nói chỉ vì thấy mặt. Có thể xin thêm khung trước hoặc sau "
        "ở mốc ms nằm trong clip. Chỉ trả object JSON theo ID, từng giá trị là "
        "{\"speaker\":\"tên Hán hoặc ?\",\"listener\":\"tên Hán hoặc ?\",\"confidence\":\"high/low\"} "
        "hoặc {\"frame_ms\":[mốc,...]} khi cần thêm ảnh. Hồ sơ: " + str(vision_speakers.cast(bible)))}]
    for i in ids:
        row = lines[i]
        contents.append({"type": "text", "text": f"{i}|" + packet([(row["start_ms"], row["end_ms"],
            translate.mandarin(row), translate.heard(row), translate.voice(row))])})
        records = local.get(str(i), [])
        if records:
            path = samples / f"{records[len(records) // 2]['sample']:05d}.jpg"
            contents.append(vision_speakers._image(path, "agy"))
    answer, _ = client.chat("Xác minh vai thoại phim Trung", contents, json_mode=True, attempts=1,
                             tag={"kind": "selective-verify", "lines": len(ids)})
    data = translate.extract_json_object(answer)
    if not isinstance(data, dict) or not set(data) <= {str(i) for i in ids}:
        raise ValueError("Unexpected cue ID in selective vision response")
    data = {key: value for key, value in data.items() if isinstance(value, dict)}
    extra = set()
    for key, record in data.items():
        times = record.get("frame_ms")
        if isinstance(times, list):
            extra.update((int(key), round(t)) for t in times[:2] if type(t) in (int, float) and 0 <= t < duration)
    return data, sorted(extra)


def call_extra(client, root, video, lines, requested, bible):
    contents = [{"type": "text", "text": (
        "Ảnh bổ sung đã xin. Trả đúng object JSON theo từng ID đã nhận ảnh, "
        "mỗi giá trị gồm speaker, listener, confidence high/low. Dùng ? nếu không đủ chứng cứ. "
        f"Hồ sơ: {vision_speakers.cast(bible)}")}]
    for i, ms in requested:
        picture = root / f"extra-{i}-{ms}.jpg"
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", f"{ms / 1000:.3f}",
                        "-i", str(video), "-vf", "scale=768:-2", "-frames:v", "1", str(picture)], check=True)
        contents.append({"type": "text", "text": f"{i}|ID {i} tại {ms} ms. {translate.mandarin(lines[i])}"})
        contents.append(vision_speakers._image(picture, "agy"))
    answer, _ = client.chat("Xác minh ca Vision chưa chắc", contents, json_mode=True, attempts=1,
                            tag={"kind": "selective-extra", "lines": len({i for i, _ in requested})})
    data = translate.extract_json_object(answer)
    if not isinstance(data, dict) or not set(data) <= {str(i) for i, _ in requested}:
        raise ValueError("Unexpected cue ID in selective extra response")
    return {key: value for key, value in data.items() if isinstance(value, dict)}


def stable_face(records):
    """Only a persistent solo face in one shot can seed speaker lookup."""
    if (len(records) < 2 or len({r["shot"] for r in records}) != 1
            or any(len(r["clusters"]) != 1 for r in records)):
        return None
    cluster = records[0]["clusters"][0]
    return cluster if all(r["clusters"] == [cluster] for r in records) else None


def verified_pairs(results, bible):
    known = {entry["zh"] for entry in bible.get("characters", [])}
    known.update(name.strip() for entry in bible.get("relationships", [])
                 for name in entry.get("pair", "").split("→") if name.strip() not in ("", "?", "？"))
    pairs = {}
    for key, result in results.items():
        speaker, listener = result.get("speaker"), result.get("listener")
        if result.get("confidence") == "high" and speaker in known and listener in known and speaker != listener:
            pairs[int(key)] = speaker, listener
    return pairs


def select_vision_cues(lines, local, voices, solos, seeds):
    """Spend at most four image cues per 16 dialogue cues, distributed in time."""
    interruptions = set()
    for i in range(1, len(lines) - 1):
        if (lines[i]["end_ms"] - lines[i]["start_ms"] <= 850
                and lines[i + 1]["start_ms"] - lines[i - 1]["end_ms"] <= 2600):
            interruptions.update((i - 1, i, i + 1))

    def priority(i):
        frames = local.get(str(i), [])
        adjacent = [j for j in (i - 1, i + 1) if j in voices
                    and abs(lines[i]["start_ms"] - lines[j]["start_ms"]) <= 4000]
        different_voice = i in voices and any(float(voices[i] @ voices[j]) < 0.65 for j in adjacent)
        changes = len({row["shot"] for row in frames}) > 1
        crowded = any(len(row["clusters"]) > 1 for row in frames)
        return (3 * (i in interruptions) + 2 * (i in seeds) + 2 * changes
                + 2 * different_voice + crowded + (solos[i] is not None))

    selected = []
    for start in range(0, len(lines), 16):
        candidates = [i for i in range(start, min(start + 16, len(lines))) if local.get(str(i))]
        selected.extend(sorted(candidates, key=priority, reverse=True)[:4])
    return sorted(selected)


def resolve(args, root, evidence, lines, bible, local, duration):
    with np.load(evidence / "voice.npz") as audio:
        ids = audio["ids"].tolist()
        vectors = audio["vectors"]
    voices = dict(zip(ids, gpu_unit(vectors).cpu().numpy(), strict=True)) if ids else {}
    solos = {i: stable_face(local.get(str(i), [])) for i in range(len(lines))}
    candidates = defaultdict(list)
    for i, cluster in solos.items():
        if cluster is not None and i in voices:
            candidates[cluster].append(i)
    seeds = {i for group in candidates.values() if len(group) >= 3 for i in (group[0], group[len(group) // 2])}
    selected = select_vision_cues(lines, local, voices, solos, seeds)
    write(root / "selection.json", {"selected": selected, "seed_candidates": sorted(seeds)})
    sent, extras, results, labels, local_hits = set(), [], {}, {}, set()
    client = AgyClient(model=MODEL, max_concurrent=4)

    def ask(indices):
        def verify(batch):
            data, requested = call_vision(client, evidence / "samples", lines, batch, local, bible, duration)
            if requested:
                data.update(call_extra(client, root, args.video, lines, requested, bible))
            return data, requested

        batches = [indices[offset:offset + 12] for offset in range(0, len(indices), 12)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            sent.update(indices)
            for data, requested in pool.map(verify, batches):
                results.update(data)
                extras.extend(requested)
                write(root / "vision-responses.json", results)

    try:
        ask(selected)
        anchors = verified_pairs(results, bible)
        for i, cluster in solos.items():
            if i in sent or cluster is None or i not in voices:
                continue
            matching = [j for j in candidates[cluster] if j in anchors
                        and local[str(i)][0]["shot"] == local[str(j)][0]["shot"]
                        and abs(lines[i]["start_ms"] - lines[j]["start_ms"]) <= 8000
                        and float(voices[i] @ voices[j]) >= 0.80 and lines[i].get("gender") == lines[j].get("gender")]
            pairs = {anchors[j] for j in matching}
            if len(matching) >= 2 and len(pairs) == 1:
                pair = next(iter(pairs))
                seen_ref = {name for frame in local[str(i)] for name in frame["references"]}
                if not seen_ref or seen_ref == {pair[0]}:
                    labels[i] = ">".join(pair)
                    local_hits.add(i)
        labels.update({i: ">".join(pair) for i, pair in verified_pairs(results, bible).items()})
    finally:
        client.close()
        write(root / "vision-stats.json", {"cues": len(lines), "local": sorted(local_hits),
                                          "sent_to_agy": sorted(sent), "extra_frames": extras,
                                          "labelled": len(labels), "voice_vectors": len(ids)})
    return labels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--project-dir", type=Path, required=True)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--voice-python", type=Path, required=True)
    parser.add_argument("--reuse-local", type=Path, help="Reuse only locally collected frames, tracks and voice vectors")
    args = parser.parse_args()
    root = args.base.resolve() / ("selective-vision-retest" if args.reuse_local else "selective-vision")
    root.mkdir()
    started = time.perf_counter()
    ok = False
    try:
        run(args, root)
        ok = True
    finally:
        write(root / "total.json", {"seconds": time.perf_counter() - started, "ok": ok})


def run(args, root):
    locked = args.base / "locked"
    lines, book, bible = (load(locked / name) for name in ("lines.json", "project-bible-before.json", "shared-bible.json"))
    os.environ["DUB_CLOUD_LOG"] = str(root / "requests.jsonl")
    os.environ["DUB_CLOUD_TRACE"] = str(root / "responses.jsonl")
    cv2.setNumThreads(2)
    evidence = args.reuse_local.resolve() if args.reuse_local else root
    if args.reuse_local:
        if evidence != args.base.resolve() / "selective-vision":
            raise ValueError("Local evidence must be the checkpoint of this segment")
        with measured(root / "profiles", "reuse-local-evidence", root.name):
            local = load(evidence / "tracking.json")["cues"]
            write(root / "local-inputs.json", {name: digest(evidence / name)
                                                for name in ("tracking.json", "voice.npz", "model-digests.json")})
    else:
        with measured(root / "profiles", "model-setup", root.name):
            write(root / "model-digests.json", acquire(args.models))
        with measured(root / "profiles", "scene-face-track", root.name):
            shots, local, counts, refs = collect(args, lines, root, book)
            write(root / "tracking.json", {"shots_ms": shots, "cues": local, "cluster_counts": counts, "portrait_count": refs})
        gate(root, "scene-face-track")
        with measured(root / "profiles", "voice-embeddings", root.name):
            embed_voice(args, root)
        gate(root, "voice-embeddings")
    seconds = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                        "-of", "csv=p=0", str(args.video)], text=True)
    usage(root, "quota-before")
    try:
        with measured(root / "profiles", "selective-agy", root.name):
            labels = resolve(args, root, evidence, lines, bible, local, int(float(seconds) * 1000))
            write(root / "labels.json", labels)
        with measured(root / "profiles", "save-bible-copy", root.name):
            # QA extension retains verified pair evidence without changing the app's Bible schema or user store.
            write(root / "bible-copy.json", {**book, "qa_selective_pairs": labels})
            if load(root / "bible-copy.json")["qa_selective_pairs"] != load(root / "labels.json"):
                raise ValueError("Could not read verified pairs back from the isolated Bible")
    finally:
        usage(root, "quota-after")


if __name__ == "__main__":
    main()
