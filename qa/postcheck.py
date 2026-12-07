"""Post-check a finished job directory and write postcheck.json plus a browsable HTML report.

Usage: python qa/postcheck.py JOB_DIR [JOB_DIR ...] [--out DIR]

Reads subtitles.json (OCR cues), translation.json.refined.json (homophone repairs and discourse),
translation.json.final-bible.json or translation.json.bible.json, and translation.json. No GPU.
"""
import argparse
import html
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from common import read_json, write_json  # noqa: E402
from postcheck_rules import STAGES, as_dict, run_checks, summarize  # noqa: E402
from translate import mandarin  # noqa: E402

STAGE_LABELS = {"segment": "Cắt câu/thời gian", "ocr": "OCR", "asr": "ASR", "fusion": "Ghép nguồn",
                "refine": "Sửa đồng âm", "bible": "Hồ sơ phim/tên", "discourse": "Vai xưng hô",
                "translate": "Dịch"}


def _optional(path, default):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return default


def load_job(job):
    translation = read_json(job / "translation.json")
    refined = _optional(job / "translation.json.refined.json", {}).get("lines") or []
    lines = []
    for i, row in enumerate(translation):
        merged = dict(row)
        if i < len(refined) and refined[i].get("start_ms") == row["start_ms"]:
            for key in ("zh_corrected", "discourse"):
                if key in refined[i] and key not in merged:
                    merged[key] = refined[i][key]
        lines.append(merged)
    bible = (_optional(job / "translation.json.final-bible.json", {}).get("bible")
             or _optional(job / "translation.json.bible.json", {}).get("bible") or {})
    # Jobs translated before final-bible.json existed kept the LLM-resolved names in names.json.
    names = _optional(job / "translation.json.names.json", {}).get("names") or {}
    if names and not (job / "translation.json.final-bible.json").is_file():
        bible = {**bible, "characters": [
            {**c, "vi": c.get("vi") or names.get(c.get("zh"), "")} for c in bible.get("characters") or []]}
    cues = _optional(job / "subtitles.json", {}).get("cues") or []
    return lines, bible, cues


def postcheck(job):
    lines, bible, cues = load_job(job)
    profile, issues = run_checks(lines, bible, cues)
    by_line = {}
    for issue in issues:
        by_line.setdefault(issue.line, []).append(as_dict(issue))
    report = {
        "job": str(job), "profile": {"id": profile.id, "version": profile.version},
        "lines_total": len(lines), "lines_flagged": len([k for k in by_line if k >= 0]),
        "summary": summarize(issues),
        "film_issues": by_line.get(-1, []),
        "lines": [
            {"i": i, "start_ms": row["start_ms"], "end_ms": row["end_ms"], "zh": row.get("zh"),
             "zh_final": mandarin(row), "asr": row.get("subtitle_asr"), "source": row.get("subtitle_primary") or "asr",
             "discourse": row.get("discourse"), "vi": row.get("vi"), "issues": by_line.get(i, [])}
            for i, row in enumerate(lines)
        ],
    }
    return report


def render_html(reports):
    def esc(value):
        return html.escape(str(value if value is not None else ""))

    parts = ["<!doctype html><meta charset=utf-8><title>Hậu kiểm</title><style>"
             "body{font:14px system-ui;margin:24px;color:#222}table{border-collapse:collapse;width:100%;margin:12px 0}"
             "td,th{border:1px solid #ddd;padding:4px 6px;vertical-align:top}th{background:#f4f4f4;text-align:left}"
             ".error{background:#fde8e8}.warn{background:#fff6dc}.info{color:#666}.sev{font-weight:600}"
             "label{margin-right:12px}</style>",
             "<h1>Hậu kiểm theo stage</h1><p>Lọc: "
             + "".join(f"<label><input type=checkbox checked data-stage={s}> {STAGE_LABELS[s]}</label>" for s in STAGES)
             + "<label><input type=checkbox id=showinfo> hiện mục info</label></p>"]
    for report in reports:
        summary = report["summary"]["by_stage"]
        parts.append(f"<h2>{esc(Path(report['job']).name)} · profile {esc(report['profile']['id'])}</h2>")
        parts.append(f"<p>{report['lines_flagged']}/{report['lines_total']} câu có cảnh báo.</p><table><tr><th>Stage</th>"
                     "<th>error</th><th>warn</th><th>info</th></tr>"
                     + "".join(f"<tr><td>{STAGE_LABELS[s]}</td><td>{c['error']}</td><td>{c['warn']}</td><td>{c['info']}</td></tr>"
                               for s, c in summary.items() if any(c.values()))
                     + "</table>")
        if report["film_issues"]:
            parts.append("<h3>Hồ sơ phim</h3><ul>" + "".join(
                f"<li class={esc(x['severity'])}>[{esc(x['code'])}] {esc(x['message'])}</li>" for x in report["film_issues"]) + "</ul>")
        parts.append("<table><tr><th>#</th><th>Thời gian</th><th>Nguồn Trung</th><th>ASR</th><th>Vai</th>"
                     "<th>Bản Việt</th><th>Lỗi ở bước</th></tr>")
        for row in report["lines"]:
            if not row["issues"]:
                continue
            worst = "error" if any(x["severity"] == "error" for x in row["issues"]) else (
                "warn" if any(x["severity"] == "warn" for x in row["issues"]) else "info")
            stages = " ".join(sorted({x["stage"] for x in row["issues"]}))
            disc = row["discourse"] or {}
            issues = "<br>".join(
                f"<span class='sev {esc(x['severity'])}' data-stage={esc(x['stage'])}>{STAGE_LABELS[x['stage']]}: "
                f"{esc(x['message'])}</span>" for x in row["issues"])
            parts.append(
                f"<tr class='{worst}' data-stages='{stages}' data-worst='{worst}'><td>{row['i']}</td>"
                f"<td>{row['start_ms'] / 1000:.1f}–{row['end_ms'] / 1000:.1f}s</td>"
                f"<td>{esc(row['zh_final'])}<br><small>{esc(row['source'])}</small></td>"
                f"<td>{esc(' / '.join(row['asr'] or []))}</td>"
                f"<td>{esc(disc.get('rel', ''))} {esc(disc.get('s', ''))}/{esc(disc.get('o', ''))}</td>"
                f"<td>{esc(row['vi'])}</td><td>{issues}</td></tr>")
        parts.append("</table>")
    parts.append("<script>function f(){const on=[...document.querySelectorAll('[data-stage]:checked')].map(e=>e.dataset.stage);"
                 "const info=document.getElementById('showinfo').checked;document.querySelectorAll('tr[data-stages]').forEach(r=>{"
                 "const ok=r.dataset.stages.split(' ').some(s=>on.includes(s));r.style.display=ok&&(info||r.dataset.worst!=='info')?'':'none'})}"
                 "document.querySelectorAll('input').forEach(e=>e.onchange=f);f()</script>")
    return "".join(parts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, help="directory for postcheck.json files and postcheck.html")
    args = parser.parse_args()
    reports = []
    for job in args.jobs:
        report = postcheck(job)
        target = (args.out / f"{job.name}.postcheck.json") if args.out else job / "postcheck.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        write_json(target, report)
        reports.append(report)
        counts = report["summary"]["by_stage"]
        print(job.name, report["profile"]["id"], " ".join(
            f"{s}={c['error']}e/{c['warn']}w" for s, c in counts.items() if c["error"] or c["warn"]))
    html_path = (args.out or args.jobs[0]) / "postcheck.html"
    html_path.write_text(render_html(reports), encoding="utf-8")
    print(html_path)
