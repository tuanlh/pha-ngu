"""Isolated text-first, risk-selected Vision experiment."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import time

from compact_project_trial import (AgyClient, MODEL, REVIEW_SYSTEM, SOURCE_DETAIL_REVIEW, TSV_SYSTEM,
                                   TsvPolicy, digest, gate, load, packet, parse, phase, requests,
                                   translate, usage, vision_speakers, write)

TEXT_STEPS = {"user_input", "agent_response"}


def ranges(size, width):
    return [range(start, min(start + width, size + 1)) for start in range(1, size + 1, width)]


def split_flags(answer):
    lines = answer.strip().splitlines()
    if lines and lines[0].startswith("```") and lines[-1] == "```":
        lines = lines[1:-1]
    plain, divider, markers = "\n".join(lines).partition("\nRISKS\n")
    if not divider:
        if plain.endswith("\nRISKS"):
            return plain.removesuffix("\nRISKS"), ""
        raise ValueError("Missing RISKS delimiter")
    return plain, markers


def risks(answer, span):
    if answer.strip() in ("", "OK"):
        return {}
    result = {}
    for line in answer.strip().splitlines():
        fields = line.split("\t")
        if len(fields) != 2 or not fields[0].isascii() or not fields[0].isdecimal():
            raise ValueError("Invalid risk row")
        i = int(fields[0])
        if i not in span or i in result or not fields[1].strip():
            raise ValueError("Risk outside the owned range or without a reason")
        result[i] = fields[1].strip()
    return result


def freeze(lines, draft_flags, independent_flags):
    ids = sorted(draft_flags.keys() | independent_flags.keys())
    frames = set(ids)
    for i in ids:
        for j in (i - 1, i + 1):
            if not 1 <= j <= len(lines):
                continue
            left, right = sorted((i, j))
            if lines[right - 1]["start_ms"] - lines[left - 1]["end_ms"] <= 1800:
                frames.add(j)
    return {"draft": draft_flags, "independent": independent_flags, "risk_cues": ids, "frame_cues": sorted(frames)}


class Trial:
    def __init__(self, args, root):
        self.root, self.clip = root, args.clip
        self.checkpoint = args.resume_continuity or root
        locked = args.base / "locked"
        self.lines = load(locked / "lines.json")
        self.bible = load(locked / "shared-bible.json")
        self.prior = locked / "project-bible-before.json"
        inputs = load(locked / "inputs.json")
        if len(self.lines) != 337 or inputs["offset_ms"] != 0 or inputs["model"] != MODEL:
            raise ValueError("Expected the frozen 337-cue first clip")
        if load(self.prior)["project_id"] != "proj-1798201050037097700-5264":
            raise ValueError("Unexpected Project")
        write(root / "inputs.json", {"locked": inputs, "cues": digest(locked / "lines.json"),
              "bible": digest(locked / "shared-bible.json"), "prior": digest(self.prior), "clip": digest(self.clip)})
        self.sessions = {}
        self.policy = TsvPolicy(self.bible, "", include_role_hints=False)

    def source(self, span):
        return packet((i, row["start_ms"], row["end_ms"], translate.mandarin(row), translate.heard(row),
                       translate.voice(row)) for i in range(max(1, span.start - 4), min(len(self.lines) + 1, span.stop + 4))
                      if (row := self.lines[i - 1]))

    def text(self, client, kind, system, body, count):
        with (self.root / "prompts.jsonl").open("a", encoding="utf8") as file:
            print(json.dumps({"kind": kind, "system": system, "body": body}, ensure_ascii=False), file=file)
        reply, truncated = client.chat(system, body, attempts=1, timeout=150, tag={"kind": kind, "lines": count})
        log = requests(self.root)
        step = log[-1]
        session = step.get("conversation_id")
        if (truncated or not session or step.get("recycled") or not step.get("ok")
                or set(step.get("step_types", ())) - TEXT_STEPS or "agent_response" not in step.get("step_types", ())):
            raise ValueError(f"Invalid text request evidence for {kind}")
        if self.sessions.setdefault(kind, session) != session or len(set(self.sessions.values())) != len(self.sessions):
            raise ValueError("Text phase changed or reused a conversation")
        return reply

    def draft(self):
        draft, flags = {}, {}
        with closing(AgyClient(model=MODEL, max_concurrent=4)) as client:
            for span in ranges(len(self.lines), 36):
                header = self.policy.header if span.start == 1 else self.policy.columns
                reply = self.text(client, "d-translate", TSV_SYSTEM + "\nSau các hàng TSV, bắt buộc thêm phần RISKS theo yêu cầu.",
                    f"{header}\nID cần trả: {span.start}–{span.stop - 1}.\n"
                    "Sau đủ TSV, thêm một dòng RISKS và các dòng ID TAB lý do ngắn. "
                    "Tự đánh dấu ca cần ảnh để giải quyết mơ hồ vai, người nghe, lượt thoại hoặc nghĩa theo cảnh. "
                    "Để phần RISKS trống nếu không có.\n" + self.source(span), len(span))
                rows, selected = split_flags(reply)
                draft.update(parse(rows, span))
                flags.update(risks(selected, span))
                (self.root / "draft.tsv").write_text(packet((i, *row) for i, row in draft.items()), encoding="utf8")
                write(self.root / "draft-risks.json", flags)
        return draft, flags

    def review(self, draft):
        found = {}
        with closing(AgyClient(model=MODEL, max_concurrent=4)) as client:
            for span in ranges(len(self.lines), 48):
                header = self.policy.header if span.start == 1 else self.policy.columns
                body = (f"{header}\nChỉ chấm ID {span.start}–{span.stop - 1}. Đọc hết nguồn và nháp. "
                        "Chỉ trả TSV hai cột ID và lý do ở mốc cần kiểm ảnh. Chú ý lời hỏi đáp, người ngoài "
                        "khung, câu đổi người nói, xưng hô, hoặc nghĩa không đủ chứng cứ từ chữ. "
                        "Ghi cả các thẻ liên tiếp thuộc cùng lượt nghi vấn. Nếu không có, trả OK.\n"
                        + self.source(span) + "\nNháp:\n" + packet((i, *draft[i]) for i in span))
                reply = self.text(client, "d-independent-text-review",
                    "Bạn rà độc lập thoại Trung–Việt từ dữ liệu chữ trong yêu cầu. Không dùng công cụ hay tệp ngoài.",
                    body, len(span))
                found.update(risks(reply, span))
                write(self.root / "independent-risks.json", found)
        return found

    def images(self):
        frozen_path = self.root / "risks-frozen.json"
        if digest(frozen_path) != (self.root / "risks-frozen.sha256").read_text().strip():
            raise ValueError("Risk manifest changed before image preparation")
        ids = load(frozen_path)["frame_cues"]
        folder = self.root / "frames"
        return vision_speakers.cut_frames(self.clip, [self.lines[i - 1] for i in ids], folder)

    def vision(self):
        frozen = load(self.root / "risks-frozen.json")
        ids = frozen["frame_cues"]
        why = {int(i): v for key in ("draft", "independent") for i, v in frozen[key].items()}
        result = {}
        with closing(AgyClient(model=MODEL, max_concurrent=4)) as client:
            def ask(group):
                content = [{"type": "text", "text": "Đối chiếu khung và chữ. Trả JSON object theo ID, giá trị là "
                            "object gồm speaker, listener, confidence và evidence ngắn. Dùng ? khi không đủ. "
                            "Đừng coi người hiện trên hình mặc nhiên là người nói.\n" + vision_speakers.cast(self.bible)}]
                for i in group:
                    line = self.lines[i - 1]
                    text = f"ID {i}: {translate.mandarin(line)}. Điểm cần kiểm: {why.get(i, 'Ngữ cảnh sát cue nghi vấn')}"
                    content.extend([{"type": "text", "text": text},
                        vision_speakers._image(self.root / "frames" / vision_speakers.frame_name(line), "agy")])
                answer, cut = client.chat("Chỉ đọc dữ liệu thoại và ảnh được cung cấp, không gọi công cụ.",
                                          content, json_mode=True, attempts=1, timeout=100,
                                          tag={"kind": "d-vision", "lines": len(group)})
                rows = translate.extract_json_object(answer)
                if cut or not isinstance(rows, dict) or not set(rows) <= set(map(str, group)):
                    raise ValueError("Unexpected Vision response")
                return rows

            with ThreadPoolExecutor(max_workers=4) as pool:
                for rows in pool.map(ask, [ids[start:start + 12] for start in range(0, len(ids), 12)]):
                    result.update(rows)
                    write(self.root / "vision-evidence.json", result)
        return result

    def revise(self, draft, images, continuity=False, compact=False):
        changed = {}
        kind = "d-continuity-review" if continuity else "d-vision-fix"
        selected = set(load(self.checkpoint / "risks-frozen.json")["frame_cues"])
        spans = [span for span in ranges(len(self.lines), 60 if compact else 48) if continuity or selected.intersection(span)]
        if not spans:
            return draft
        with closing(AgyClient(model=MODEL, max_concurrent=4)) as client:
            for ordinal, span in enumerate(spans):
                nearby = range(max(1, span.start - 4), min(len(self.lines) + 1, span.stop + 4))
                evidence = {str(i): images[str(i)] for i in nearby if str(i) in images}
                header = self.policy.header if ordinal == 0 else self.policy.columns
                body = (f"{header}\nChỉ sửa ID {span.start}–{span.stop - 1}. "
                        "Rà người nói, người nghe và xưng hô qua thẻ liền trước, liền sau. "
                        "Rà toàn nhóm khi một lượt thoại bị chia thẻ. Hình chỉ là chứng cứ hỗ trợ. "
                        "Giữ câu đủ nghĩa và đúng vai. Nếu đúng hết trả OK.\n" + self.source(span)
                        + "\nNháp và ngữ cảnh sát biên:\n"
                        + packet((i, *(changed.get(i) or draft[i])) for i in nearby)
                        + "\nChứng cứ hình theo ID:\n" + json.dumps(evidence, ensure_ascii=False))
                system = REVIEW_SYSTEM + SOURCE_DETAIL_REVIEW
                if compact:
                    trimmed = [(i, value.get("speaker", "?"), value.get("listener", "?"), value.get("confidence", "?"))
                               for i, value in evidence.items() if isinstance(value, dict)]
                    body = (f"{header}\nID được sửa {span.start}–{span.stop - 1}. "
                            "Rà mạch thoại như các lượt liền nhau. Ưu tiên phát hiện đổi sai người nói hoặc người nghe "
                            "qua thẻ, ngôi xưng sai và ý trọng yếu bị đổi. Xem cả bốn câu ngữ cảnh mỗi mép. "
                            "Trả bốn cột TSV cho cue cần sửa hoặc OK.\n" + self.source(span)
                            + "\nNháp:\n" + packet((i, *(changed.get(i) or draft[i])) for i in nearby)
                            + "\nNhãn ảnh tham khảo, ID/người nói/người nghe/tin cậy:\n" + packet(trimmed))
                    system = TSV_SYSTEM
                reply = self.text(client, kind, system, body, len(span))
                changed.update(parse(reply, span, review=True))
                (self.root / f"{kind}.tsv").write_text(packet((i, *row) for i, row in changed.items()), encoding="utf8")
        return draft | changed


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("clip", type=Path)
    cli.add_argument("--resume-continuity", action="store_true", help="Remeasure a slow final review from frozen earlier stages")
    args = cli.parse_args()
    args.base, args.clip = args.base.resolve(), args.clip.resolve()
    if args.clip.parent != args.base / "clips" or not args.clip.name.endswith("Phần 01 - 01.mp4"):
        cli.error("Only the first cut of Part 01 is authorized")
    source = args.base / "risk-first-d"
    args.resume_continuity = source if args.resume_continuity else None
    root = args.base / ("risk-first-d-continuity-retest" if args.resume_continuity else "risk-first-d")
    root.mkdir()
    os.environ.update(DUB_CLOUD_VISION="0", DUB_CLOUD_LOG=str(root / "requests.jsonl"),
                      DUB_CLOUD_TRACE=str(root / "responses.jsonl"), DUB_AGY_AUDIT_STEPS="1",
                      DUB_AGY_TIMING=str(root / "timing.jsonl"))
    os.environ.pop("DUB_AGY_REUSE_TEXT_POLICY", None)
    started = time.perf_counter()
    ok = False
    try:
        trial = phase(root, "bind-inputs", lambda: Trial(args, root))
        usage(root, "quota-before")
        if args.resume_continuity:
            if (load(source / "inputs.json") != load(root / "inputs.json")
                    or load(source / "continuity-review-gate.json")["continue"]
                    or not load(source / "vision-fix-gate.json")["continue"]
                    or digest(source / "risks-frozen.json") != (source / "risks-frozen.sha256").read_text().strip()):
                raise ValueError("Continuity recovery requires the original validated input and stopped checkpoint")
            ids = range(1, len(trial.lines) + 1)
            amended = parse((source / "draft.tsv").read_text(encoding="utf8"), ids)
            repair = (source / "d-vision-fix.tsv").read_text(encoding="utf8")
            if repair.strip():
                amended.update(parse(repair, ids, review=True))
            evidence = load(source / "vision-evidence.json")
            write(root / "reused.json", {name: digest(source / name) for name in
                  ("draft.tsv", "risks-frozen.json", "vision-evidence.json", "d-vision-fix.tsv")})
        else:
            draft, flags = phase(root, "translate", trial.draft)
            gate(root, "translate")
            independent = phase(root, "independent-text-review", lambda: trial.review(draft))
            gate(root, "independent-text-review")
            locked = freeze(trial.lines, flags, independent)
            path = root / "risks-frozen.json"
            write(path, locked)
            (root / "risks-frozen.sha256").write_text(digest(path), encoding="ascii")
            phase(root, "prepare-frames", trial.images)
            gate(root, "prepare-frames")
            evidence = phase(root, "vision", trial.vision)
            gate(root, "vision")
            amended = phase(root, "vision-fix", lambda: trial.revise(draft, evidence))
            gate(root, "vision-fix")
        final = phase(root, "continuity-review", lambda: trial.revise(
            amended, evidence, continuity=True, compact=bool(args.resume_continuity)))
        gate(root, "continuity-review")
        artifact = [{**line, "speaker_guess": f"{final[i][0]}>{final[i][1]}",
                     "vi": translate.guard_unclear_dialogue(line, final[i][2])}
                    for i, line in enumerate(trial.lines, 1)]
        write(root / "translation.json", artifact)
        (root / "translation.tsv").write_text(packet(
            (i, row["start_ms"], row["end_ms"], *final[i][:2], row["vi"])
            for i, row in enumerate(artifact, 1)), encoding="utf8")
        write(root / "sessions.json", trial.sessions)
        ok = True
    finally:
        usage(root, "quota-after")
        write(root / "total.json", {"seconds": time.perf_counter() - started, "ok": ok})


if __name__ == "__main__":
    main()
