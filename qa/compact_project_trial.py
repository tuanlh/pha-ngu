"""Isolated Helium Medium TSV experiment on one Phá Ngữ Project clip."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

from telemetry import digest, measured

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from agy_client import AgyClient, get_usage
import cloud_translate as translate
import project_bible
import vision_speakers


MODEL = "gemini-helium-medium"
TSV_SYSTEM = """Bạn dịch thoại Trung sang Việt để thuyết minh. Giữ đúng ai nói với ai, vai vế, ngôi, phủ định,
số lượng, điều kiện và chiều hành động. OCR và ASR có thể sai. Dùng cả hai với mạch truyện và hồ sơ phim;
đừng suy đoán tên, vai hay nội dung để lấp chỗ thiếu chứng cứ. Không gán người được gọi là người nói.
Giữ khẩu ngữ tự nhiên, ngắn, đủ ý. Từng cue thuộc đúng khoảng thời gian của nó. Không gộp, thêm hoặc bỏ cue.
Chỉ xuất TSV không tiêu đề, không markdown. Bốn cột ID, người nói (tên Hán hoặc ?), người nghe (tên Hán
hoặc ?), câu Việt. Giữ cả hai cột vai kể cả khi không chắc. Không dùng tab hoặc xuống dòng trong một ô.
Chỉ dùng dữ liệu đính kèm trong tin nhắn. Không gọi công cụ, đọc file hay dùng dữ liệu ngoài."""
REVIEW_SYSTEM = TSV_SYSTEM + """
Rà từng cue đối chiếu chữ nguồn và nháp, ưu tiên đảo vai, sai xưng hô, nghĩa, phủ định, số, sót và lặp.
Chỉ trả các cue cần sửa bằng cùng định dạng hoặc đúng một từ OK nếu mọi cue đạt."""
SOURCE_DETAIL_REVIEW = (
    "\nĐối chiếu cả tên đơn vị và con số. Không biến ngày thành bữa, hoặc dùng tên tiền Việt "
    "thay một đơn vị riêng của nguồn. Khi đổi đơn vị cân nặng, phải xác định đúng hệ đo theo thời đại "
    "của cảnh và đổi cả số. Nếu không đủ căn cứ quy đổi, dùng tên đơn vị nguồn rõ nghĩa. "
    "Đọc thành ngữ trong lĩnh vực của cảnh, giữ chi tiết hành động đã được xác lập bởi các lượt kề. "
    "Nếu thành ngữ nói về vận may trong một hoạt động cụ thể, giữ cả hoạt động đó và chiều may/rủi. "
    "Cùng một người có thể nêu lý do ở một cue rồi nhắc lại lý do ấy bằng từ rõ hơn ở cue xa hơn. "
    "Khi tên người hay cách gọi có thể là chữ nghe nhầm, giữ phần quan hệ hoặc địa điểm đã rõ. "
    "Không tự thêm giới tính, danh tính hay tách một người thành hai đối tượng trong cả cụm. "
    "Khi một tên địa điểm bổ nghĩa cho từ chỉ người trong cùng thẻ, dịch thành người ở địa điểm đó, "
    "không ngắt thành tên địa điểm rồi đến một người riêng. "
    "Không sửa câu đã đủ nghĩa và đúng vai chỉ vì có thể viết theo cách khác."
)


def packet(rows):
    return "".join("\t".join(str(value).replace("\\", "\\\\").replace("\t", "\\t")
                             .replace("\r", "\\r").replace("\n", "\\n")
                             for value in row) + "\n" for row in rows)


def parse(text, ids, review=False):
    if review and text.strip() == "OK":
        return {}
    rows = {}
    lines = text.strip().splitlines()
    if lines and lines[0] in ("\x60\x60\x60tsv", "\x60\x60\x60") and lines[-1] == "\x60\x60\x60":
        lines = lines[1:-1]
    for line in lines:
        row = [re.sub(r"\\([\\trn])", lambda m: {"t": "\t", "r": "\r", "n": "\n", "\\": "\\"}[m[1]], field)
               for field in line.split("\t")]
        if len(row) != 4 or not row[0].isascii() or not row[0].isdecimal():
            raise ValueError(f"Invalid TSV row for IDs {ids.start}–{ids.stop - 1}")
        index = int(row[0])
        if index not in ids or index in rows or any(not field.strip() or re.search(r"[\t\r\n]", field) for field in row[1:]):
            raise ValueError(f"Unexpected, repeated or empty TSV row {index}")
        rows[index] = tuple(field.strip() for field in row[1:])
    if not rows or (not review and rows.keys() != set(ids)):
        raise ValueError(f"Missing TSV IDs {sorted(set(ids) - rows.keys())}")
    return rows


def write(path, value):
    translate.write_json(path, value)


def load(path):
    return translate.read_json(path)


def phase(root, name, operation):
    with measured(root / "profiles", name, root.name):
        return operation()


def usage(root, name):
    phase(root, name, lambda: write(root / f"{name}.json", get_usage()))


def gate(root, stage):
    start = time.perf_counter()
    print(f"Awaiting QA after {stage}: {root}", flush=True)
    decision = root / f"{stage}-decision.txt"
    while time.perf_counter() - start < 300:
        if decision.is_file():
            allowed = decision.read_text(encoding="utf8").strip() == "continue"
            write(root / f"{stage}-gate.json", {"seconds": time.perf_counter() - start, "continue": allowed})
            if allowed:
                return
            raise RuntimeError(f"Stopped at QA gate after {stage}")
        time.sleep(0.5)
    raise RuntimeError(f"Timed out at QA gate after {stage}")


def boundary_context(previous_tsv, offset_ms):
    previous = [row.split("\t", 3) for row in previous_tsv.splitlines()[-8:]]
    if any(len(row) != 4 or int(row[2]) > offset_ms for row in previous):
        raise ValueError("Previous segment context overlaps this segment or has an invalid timecode")
    # Previous IDs have their own namespace. The parser only accepts decimal IDs of this segment.
    return "\n".join("\t".join((f"TRUOC-{row[0]}", *row[1:])) for row in previous)


def prepare(args, root):
    asr, ocr, bible_path = args.asr, args.ocr, args.bible
    write(root / "inputs.json", {"asr": digest(asr), "ocr": digest(ocr), "project_bible": digest(bible_path),
                                 "offset_ms": args.offset_ms, "model": MODEL})
    book = load(bible_path)
    write(root / "project-bible-before.json", book)
    if args.boundary:
        tail = boundary_context(args.boundary.read_text(encoding="utf8"), args.offset_ms)
        (root / "boundary-context.txt").write_text(tail, encoding="utf8")
    lines = translate.normalize_dialogue(load(asr))
    evidence = translate.load_evidence(str(ocr))
    if evidence:
        lines = translate.apply_evidence(lines, evidence)
    transcript = "\n".join(translate.mandarin(row) for row in lines)
    prior, _locked = project_bible.to_translation_prior(book, transcript)
    write(root / "lines.json", lines)
    client = AgyClient(model=MODEL, max_concurrent=4)
    try:
        usage(root, "quota-before")
        raw, profile = phase(root, "text-bible", lambda: translate.bible_with_frames(
            client, lines, root / "common.json", prior, False))
        write(root / "shared-bible.json", translate.finalize(raw, lines, profile, {}))
    finally:
        client.close()
        usage(root, "quota-after")


def requests(root):
    path = root / "requests.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf8").splitlines()] if path.exists() else []


def interrupt_conflicts(lines, draft, strong):
    """Flag a reversed resumption after a very short reciprocal interruption."""
    found = {}
    for i in range(2, len(lines)):
        first, middle, last = lines[i - 2:i + 1]
        pair = strong.get(i, "").split(">")
        if len(pair) != 2 or "?" in pair or pair[0] == pair[1]:
            continue
        if strong.get(i - 2) != ">".join(pair) or strong.get(i - 1) != ">".join(reversed(pair)):
            continue
        if (re.fullmatch(r"[你您我他她啊嗯哎]{1,2}[\s。？！…]*", translate.mandarin(middle))
                and middle["end_ms"] - middle["start_ms"] <= 1000
                and middle["start_ms"] - first["end_ms"] <= 1500
                and last["start_ms"] - middle["end_ms"] <= 5000
                and re.search(r"[你您]", translate.mandarin(first))
                and re.search(r"[你您]", translate.mandarin(last))
                and draft[i + 1][:2] == tuple(reversed(pair))):
            found[i + 1] = tuple(pair)
    return found


def continuing_speaker_conflicts(lines, draft, strong):
    """Check a first-person turn continued across contiguous subtitle cards."""
    found = {}
    for i in range(1, len(lines) - 1):
        lead, first, following = lines[i - 1:i + 2]
        pair = tuple(strong.get(i, "").split(">"))
        previous = tuple(strong.get(i - 1, "").split(">"))
        next_pair = tuple(strong.get(i + 1, "").split(">"))
        gender = first.get("gender")
        if (len(pair) != 2 or "?" in pair or pair[0] == pair[1]
                or pair != previous or pair != next_pair or draft[i][:2] != pair
                or not 1 <= len(re.findall(r"[\u3400-\u9fff]", translate.mandarin(lead))) <= 7
                or not re.match(r"^\s*(?:我|咱|俺)", translate.mandarin(first))
                or not 0 <= first["start_ms"] - lead["end_ms"] <= 450
                or not 0 <= following["start_ms"] - first["end_ms"] <= 450
                or gender not in ("male", "female") or lead.get("gender") != gender
                or min(lead.get("gender_confidence") or 0, first.get("gender_confidence") or 0) < 0.90):
            continue
        for cue in (i + 1, i + 2):
            if draft[cue][0] not in ("?", pair[0]):
                found[cue] = pair
    return found


def echoed_question_risks(lines, draft):
    """Flag a potential change of speaker when a character relays a question."""
    found = {}
    for i in range(1, len(lines) - 1):
        inquiry, relay, reply = lines[i - 1:i + 2]
        first, repeated, answer = map(translate.mandarin, (inquiry, relay, reply))
        if (not first.rstrip().endswith(("?", "？")) or not repeated.rstrip().endswith(("?", "？"))
                or not re.match(r"^\s*(?:我|俺|咱)", answer)
                or not 0 <= relay["start_ms"] - inquiry["end_ms"] <= 2400
                or not 0 <= reply["start_ms"] - relay["end_ms"] <= 1800):
            continue
        core = re.sub(r"[\W_]+", "", repeated).rstrip("啊呢呀嘛吧")
        if len(core) < 4 or core not in first:
            continue
        asker, listener = draft[i][:2]
        relayer, target = draft[i + 1][:2]
        responder = draft[i + 2][0]
        if listener != "?" and listener == relayer == responder and asker != relayer and target == "?":
            last = i + 2
            if (i + 3 in draft and draft[i + 3][0] == responder
                    and lines[i + 2]["start_ms"] - reply["end_ms"] <= 1600
                    and not answer.rstrip().endswith(("。", "？", "！", ".", "?", "!"))):
                last = i + 3
            found[i + 2] = last
    return found


def echoed_question_instruction(ranges):
    return (
        "\nRà chuỗi chuyển tiếp câu hỏi ở ngay các ID sau. Một người nhắc lại câu hỏi của "
        "người khác có thể đang chuyển nó cho người thứ ba. Câu trả lời ngay sau đó có thể "
        "là lượt của người được hỏi. Cột dưới là ID đầu và cuối của lượt đáp cần rà, "
        "bao gồm thẻ kế nếu lời đáp trải qua hai thẻ. Nếu đổi người nói hoặc để chưa rõ danh tính, "
        "áp dụng nhất quán cho toàn lượt đáp, không trả lời trên chỉ một thẻ. "
        "Nếu chữ không đủ xác nhận danh tính, giữ ? và viết câu trung tính, tránh thêm "
        "đại từ hàm ý cùng người vẫn đang nói. Chỉ sửa ID thuộc dải đang rà.\n"
        + packet(ranges.items())
    )


def speaker_conflict_instruction(conflicts):
    return (
        "\nPhát hiện xung đột vai ở một câu tiếp lời qua thẻ ngắn. "
        "Đối chiếu các thẻ kề, ngôi câu và gợi ý vai tin cậy. "
        "Nếu lời gọi mở đầu nhắm đến nhiều người, giữ đầy đủ người được gọi trong lời Việt. "
        "Phải trả lại các ID sau với cặp đã đối chiếu và câu Việt đúng vai:\n"
        + packet((i, *pair) for i, pair in conflicts.items())
    )


def dialogue(root, client, lines, bible, offset_ms, labels, boundary, strong, review_echoes=False,
             review_source_details=False):
    policy = TsvPolicy(bible, boundary, include_role_hints=labels is not None)
    spans = [range(start + 1, min(start + 36, len(lines)) + 1) for start in range(0, len(lines), 36)]

    def exchange(version, span, draft=None, conflicts=None, echoes=None):
        if draft is None or echoes:
            source_from = max(1, span.start - 3)
            source_to = min(len(lines), span.stop + 2)
        else:
            source_from, source_to = span.start, span.stop - 1
        source = packet(
            (i, offset_ms + line["start_ms"], offset_ms + line["end_ms"], translate.mandarin(line),
             translate.heard(line), translate.voice(line), *((labels.get(i - 1, ""),) if labels is not None else ()))
            for i in range(source_from, source_to + 1) if (line := lines[i - 1])
        )
        system = TSV_SYSTEM if draft is None else REVIEW_SYSTEM
        if draft is not None and review_source_details:
            system += SOURCE_DETAIL_REVIEW
        shared = policy.header if span.start == 1 and draft is None else policy.columns
        body = f"{shared}\n\nChỉ trả ID {span.start}–{span.stop - 1}.\n{source}"
        if draft is not None:
            body += "\nBản nháp TSV:\n" + packet((i, *draft[i]) for i in span)
            if echoes:
                body += echoed_question_instruction(echoes)
            if conflicts:
                body += speaker_conflict_instruction(conflicts)
        with (root / "dialogue-prompts.jsonl").open("a", encoding="utf8") as file:
            print(json.dumps({"kind": version, "from": span.start, "to": span.stop - 1,
                              "system": system, "body": body}, ensure_ascii=False), file=file)
        answer, truncated = client.chat(system, body, attempts=1, timeout=150,
                                        tag={"kind": version, "lines": len(span)})
        if truncated:
            raise ValueError(f"Truncated response in {version}")
        events = [ev for ev in requests(root) if ev.get("pool") == "text" and ev.get("ok")]
        conversations = {ev.get("conversation_id") for ev in events}
        if len(conversations) != 1 or not all(conversations) or any(ev.get("recycled") for ev in events):
            raise ValueError("Text turns did not stay in one confirmed AGY session")
        if any("agent_response" not in ev.get("step_types", ())
               or set(ev["step_types"]) - {"user_input", "agent_response"} for ev in events):
            raise ValueError("Text-turn tool audit found missing or unexpected AGY steps")
        return parse(answer, span, review=draft is not None)

    draft = {}
    with measured(root / "profiles", "translate", root.name):
        for span in spans:
            draft.update(exchange("tsv-main", span))
        (root / "draft.tsv").write_text(packet((i, *draft[i]) for i in sorted(draft)), encoding="utf8")
    gate(root, "translate")
    interrupts = interrupt_conflicts(lines, draft, strong)
    continuations = continuing_speaker_conflicts(lines, draft, strong)
    conflicts = interrupts | continuations
    write(root / "interrupt-conflicts.json", interrupts)
    write(root / "continuing-speaker-conflicts.json", continuations)
    echoes = echoed_question_risks(lines, draft) if review_echoes else {}
    if review_echoes:
        write(root / "echoed-questions.json", echoes)
    changes = {}
    with measured(root / "profiles", "review-fix", root.name):
        for span in spans:
            flagged = {i: pair for i, pair in conflicts.items() if i in span}
            nearby_echoes = {first: last for first, last in echoes.items()
                             if first <= span.stop + 1 and span.start - 1 <= last}
            changes.update(exchange("tsv-review-fix", span, draft, flagged, nearby_echoes))
            for i, pair in flagged.items():
                if i not in changes or changes[i][0] != pair[0] or (i in interrupts and changes[i][1] != pair[1]):
                    raise ValueError(f"Review did not resolve speaker resumption at cue {i}")
        (root / "review-changes.tsv").write_text(packet((i, *changes[i]) for i in sorted(changes)), encoding="utf8")
        final = draft | changes
        if unresolved := interrupt_conflicts(lines, final, strong) | continuing_speaker_conflicts(lines, final, strong):
            write(root / "unresolved-interruptions.json", unresolved)
            raise ValueError("Speaker resumption conflict remains after review")
    return final


class TsvPolicy:
    def __init__(self, bible, boundary, include_role_hints=True):
        common_bible = json.dumps({key: bible.get(key) for key in ("summary", "characters",
                                "relationships", "glossary")}, ensure_ascii=False, separators=(",", ":"))
        self.columns = (
            "Phim xuyên không, phân biệt giọng hiện đại và vai vế cổ trang theo cảnh. "
            "Cột nguồn: ID, mốc đầu và cuối theo ms phim gốc, chữ nguồn, ASR nếu khác, giới tính giọng "
            "(F/M/?)"
        )
        if include_role_hints:
            self.columns += ", gợi ý vai nếu có. Gợi ý vai là tham khảo"
        self.columns += ". Từ gọi đích danh thường chỉ người nghe. Áp dụng hồ sơ phim và ngữ cảnh ở lượt đầu phiên."
        self.header = (
            f"{self.columns}\nHồ sơ phim: {common_bible}\n"
            f"Ngữ cảnh nối đoạn đã duyệt, chỉ đọc và không xuất lại: {boundary}"
        )


def run(args, parser):
    base = args.root.resolve()
    locked = base / "locked"
    if args.mode == "prepare":
        if not all((args.asr, args.ocr, args.bible)) or args.video or args.labels:
            parser.error("prepare requires --asr, --ocr and --bible only")
        root = locked
    else:
        if args.boundary:
            parser.error("previous context must be frozen by prepare")
        if args.mode == "full" and (not args.video or args.labels):
            parser.error("full requires --video only")
        if args.mode == "text" and (args.video or args.labels):
            parser.error("text accepts no video or external labels")
        if args.mode == "selective" and (args.video or not args.labels):
            parser.error("selective requires its own --labels and no --video")
        suffix = ("-echo" if args.review_echo_turns else "") + ("-source" if args.review_source_details else "")
        if suffix:
            suffix += "-retest"
        root = base / (("full-retest" if args.reuse_full else args.mode) + suffix)
    root.mkdir(parents=True)
    for key in ("DUB_CLOUD_VISION_VIDEO", "DUB_CLOUD_VISION_FRAMES", "DUB_AGY_REUSE_TEXT_POLICY"):
        os.environ.pop(key, None)
    os.environ["DUB_CLOUD_VISION"] = "1" if args.mode == "full" else "0"
    os.environ["DUB_TRANSLATION_PROFILE"] = "xuyen-khong"
    os.environ["DUB_CLOUD_LOG"] = str(root / "requests.jsonl")
    os.environ["DUB_CLOUD_TRACE"] = str(root / "responses.jsonl")
    os.environ["DUB_AGY_AUDIT_STEPS"] = "1"
    started = time.perf_counter()
    ok = False
    try:
        if args.mode == "prepare":
            prepare(args, root)
        else:
            run_arm(args, locked, root)
        ok = True
    finally:
        write(root / "total.json", {"seconds": time.perf_counter() - started, "ok": ok})


def run_arm(args, locked, root):
    lines = load(locked / "lines.json")
    bible = load(locked / "shared-bible.json")
    inputs = load(locked / "inputs.json")
    labels, strong = {}, {}
    boundary = locked / "boundary-context.txt"
    manifest = {"locked": inputs, "cues": digest(locked / "lines.json"), "bible": digest(locked / "shared-bible.json"),
                "video": digest(args.video) if args.video else None,
                "external_labels": digest(args.labels) if args.labels else None}
    if boundary.is_file():
        manifest["boundary"] = digest(boundary)
    write(root / "inputs.json", manifest)
    usage(root, "quota-before")
    client = AgyClient(model=MODEL, max_concurrent=4)
    try:
        if args.mode == "full":
            if args.reuse_full:
                def reuse():
                    if manifest != load(args.reuse_full / "inputs.json"):
                        raise ValueError("Vision retest input digest differs from the first Full Vision run")
                    cache = load(args.reuse_full / "translation.json.cloud-vision.json")
                    if cache["model"] != MODEL:
                        raise ValueError("Vision retest model differs from the first Full Vision run")
                    return {int(i): tuple(pair) for b in cache["blocks"].values() for i, pair in b["labels"].items()}

                seen = phase(root, "read-frozen-full-vision", reuse)
                stats = {"vision_requests": 0, "reused_vision": str(args.reuse_full)}
            else:
                os.environ["DUB_CLOUD_VISION_VIDEO"] = str(args.video.resolve())
                output = root / "translation.json"

                def label():
                    if args.batch_vision_frames:
                        from compact_vision_frames import prepare_frames
                        write(root / "frame-preparation.json",
                              prepare_frames(args.video, lines, vision_speakers.frames_dir(output)))
                    return vision_speakers.label_lines(
                        client, lines, translate.plan_batches(lines), bible, output, translate.mandarin)

                seen, stats = phase(root, "full-vision", label)
            visible, _, _ = translate.vision_view(lines, seen, bible)
            labels = {i: row["seen"] for i, row in enumerate(visible) if row.get("seen")}
            strong = {i: row["seen"] for i, row in enumerate(visible) if row.get("seen_high")}
            write(root / "vision-stats.json", stats)
        elif args.mode == "selective":
            book = load(args.labels)
            before = load(locked / "project-bible-before.json")
            if any(book.get(key) != before.get(key) for key in ("project_id", "revision")):
                raise ValueError("Selective labels must come from the isolated copy of this Project Bible")
            labels = {int(index): pair for index, pair in book["qa_selective_pairs"].items()}
            if not set(labels) <= set(range(len(lines))):
                raise ValueError("Selective labels have IDs outside this segment")
            strong = labels
        if args.mode != "text":
            write(root / "speaker-hints.json", labels)
        if args.mode == "full" and not args.reuse_full:
            gate(root, "full-vision")
        final = dialogue(root, client, lines, bible, inputs["offset_ms"], labels if args.mode != "text" else None,
                         boundary.read_text(encoding="utf8") if boundary.is_file() else "", strong,
                         review_echoes=args.review_echo_turns, review_source_details=args.review_source_details)
        write(root / "translation.json", [
            {**line, "vi": translate.guard_unclear_dialogue(line, final[i + 1][2]),
             "speaker_guess": ">".join(final[i + 1][:2])}
            for i, line in enumerate(lines)
        ])
        (root / "translation.tsv").write_text(packet(
            (i + 1, row["start_ms"] + inputs["offset_ms"], row["end_ms"] + inputs["offset_ms"],
             *final[i + 1][:2], row["vi"])
            for i, row in enumerate(load(root / "translation.json"))
        ), encoding="utf8")
    finally:
        client.close()
        usage(root, "quota-after")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("prepare", "full", "selective", "text"))
    parser.add_argument("root", type=Path)
    parser.add_argument("--asr", type=Path)
    parser.add_argument("--ocr", type=Path)
    parser.add_argument("--bible", type=Path)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--boundary", type=Path, help="Approved previous segment translation.tsv")
    parser.add_argument("--reuse-full", type=Path, help="Frozen Full Vision checkpoint for a dialogue-only retest")
    parser.add_argument("--offset-ms", type=int, default=0)
    parser.add_argument("--review-echo-turns", action="store_true", help="Review likely relayed questions in an isolated retest")
    parser.add_argument("--review-source-details", action="store_true", help="Check source units, durations and contextual idioms")
    parser.add_argument("--batch-vision-frames", action="store_true", help="Cut Full Vision frames in one pass for a constant-rate clip")
    args = parser.parse_args()
    if args.reuse_full and args.mode != "full":
        parser.error("--reuse-full requires full")
    if args.batch_vision_frames and (args.mode != "full" or args.reuse_full):
        parser.error("--batch-vision-frames requires a fresh Full Vision arm")
    if (args.review_echo_turns or args.review_source_details) and args.mode == "prepare":
        parser.error("Review options require a translation arm")
    run(args, parser)


if __name__ == "__main__":
    main()
