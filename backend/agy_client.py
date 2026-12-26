"""Antigravity CLI (`agy`) backend client for translation, Film Bible, Vision, and review.

Uses the official unmodified `agy` binary in headless `--input-format stream-json --output-format stream-json`
mode inside per-session temp directories. Never reads, extracts, or proxies OAuth credentials.

Session recycling is governed by active context length (default: 200,000 tokens via
`DUB_AGY_MAX_CONTEXT_TOKENS`) instead of a fixed turn count, preserving prompt cache and lowering
startup/input overhead for both text and vision sessions.

Environment variables:
- DUB_AGY_BIN                 Path to `agy` executable (default: `agy`, with `~/.local/bin/agy.exe` fallback).
- DUB_AGY_MODEL               Model slug from `agy models` (default: saved SQLite setting or `gemini-helium-high`).
- DUB_AGY_MAX_CONCURRENT      Concurrent `agy` turns (default: saved SQLite setting or 2, clamped 1..4).
- DUB_AGY_MAX_CONTEXT_TOKENS  Recycle session once active context >= N tokens (default: 200000).
- DUB_AGY_GRID_COLS           Contact-sheet columns for Vision frames (default: 3).
- DUB_AGY_GRID_ROWS           Contact-sheet rows for Vision frames (default: 2).
- DUB_AGY_PANEL_WIDTH         Max width per panel in contact sheet (default: 640).
"""

import atexit
import base64
from contextlib import closing
from datetime import datetime, timedelta, timezone
from io import BytesIO
import json
import os
from pathlib import Path
import queue
import re
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import time

import agy_timing as timing

SETTING_NAME = "cloud_api"
DEFAULT_MODEL = "gemini-helium-high"
DEFAULT_MAX_CONCURRENT = 2
MIN_CONCURRENT = 1
MAX_CONCURRENT_LIMIT = 4
DEFAULT_MAX_CONTEXT_TOKENS = 200_000
MIN_CONTEXT_TOKENS = 32_000
MAX_CONTEXT_TOKENS = 1_000_000
DEFAULT_TIMEOUT = 300
DEFAULT_ATTEMPTS = 3
LOCAL_TZ = timezone(timedelta(hours=7))

LEGACY_MODELS = {"deepseek-v4.1-flash"}

USAGE_LINE_RE = re.compile(
    r"^(?P<pool>.+?)\t(?P<label>.+?)\t(?P<pct>\d+(?:\.\d+)?)%(?:\t(?P<reset>\S+))?$"
)
LINE_NUM_RE = re.compile(r"^\s*(\d+)\s*\|")
IMAGE_DATA_RE = re.compile(r"^data:image/[^;]+;base64,(.+)$", re.S)


class AgyError(RuntimeError):
    """Raised when an `agy` CLI invocation fails in a way callers can report or retry."""

    def __init__(self, message, state=None):
        super().__init__(message)
        self.state = state or failure_state(message)

    def __str__(self):
        message = super().__str__()
        return f"[agy:{self.state}] {AGY_MESSAGES[self.state]}" if self.state else message


AGY_MESSAGES = {
    "missing_cli": "Chưa cài Antigravity CLI.",
    "login_required": "Bạn chưa đăng nhập Antigravity.",
    "session_expired": "Phiên đăng nhập Antigravity đã hết hạn.",
    "quota_exhausted": "Model đã hết hạn mức Antigravity.",
    "model_error": "Model đã chọn không trả lời được.",
    "check_error": "Không kiểm tra được Antigravity. Hãy thử lại.",
}


def failure_state(message):
    detail = message.lower()
    if re.search(r"\b(?:(?:http|error)\s+401|401\s+unauthorized)\b", detail):
        return "session_expired"
    states = {
        "session_expired": ("invalid_grant", "token expired", "expired token", "session expired",
                            "credentials expired", "unauthenticated", "invalid_token",
                            "missing authentication credential"),
        "login_required": ("not logged in", "not signed in", "authentication required",
                           "please log in", "please sign in", "agy login"),
        "quota_exhausted": ("resource_exhausted", "quota exceeded", "quota has been exceeded", "quota exhausted", "quota reached",
                            "rate limit", "http 429", "too many requests"),
        "model_error": ("model_not_found", "unknown model", "invalid model", "model not found",
                        "model is not available", "model not available"),
    }
    for state, phrases in states.items():
        if f"[agy:{state}]" in detail or any(phrase in detail for phrase in phrases):
            return state
    if "[agy:missing_cli]" in detail:
        return "missing_cli"
    return None


def authentication_status(timeout=15):
    # Output is used only to recognize an expired session, and never returned to the GUI.
    try:
        proc = subprocess.run(
            [agy_bin(), "login", "--status"], stdin=subprocess.DEVNULL, capture_output=True,
            text=True, encoding="utf-8", errors="replace", timeout=timeout,
            creationflags=_creation_flags(),
        )
    except FileNotFoundError as exc:
        raise AgyError("Chưa cài Antigravity CLI.", "missing_cli") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise AgyError("Không kiểm tra được phiên đăng nhập Antigravity.", "check_error") from exc
    if not proc.returncode:
        return
    detected = failure_state(proc.stderr + "\n" + proc.stdout)
    if detected == "session_expired":
        raise AgyError("Phiên đăng nhập Antigravity đã hết hạn.", detected)
    if proc.returncode == 1:
        raise AgyError("Bạn chưa đăng nhập Antigravity.", "login_required")
    raise AgyError("Không kiểm tra được phiên đăng nhập Antigravity.", "check_error")


def agy_bin():
    explicit = (os.environ.get("DUB_AGY_BIN") or "").strip()
    if explicit:
        return explicit
    found = shutil.which("agy")
    if found:
        return found
    if os.name == "nt" and (local_app_data := os.environ.get("LOCALAPPDATA")):
        candidate = Path(local_app_data) / "agy" / "bin" / "agy.exe"
        if candidate.is_file():
            return str(candidate)
    candidate = Path.home() / ".local" / "bin" / ("agy.exe" if os.name == "nt" else "agy")
    if candidate.is_file():
        return str(candidate)
    return "agy"


def setup(action):
    """Run the official Windows setup flow in a user-visible console."""
    if action == "install":
        with tempfile.TemporaryDirectory(prefix="pha-ngu-agy-install-") as folder:
            installer = Path(folder) / "install.ps1"
            download = (
                "$ErrorActionPreference='Stop'; "
                "Invoke-WebRequest -UseBasicParsing "
                "-Uri 'https://antigravity.google/cli/install.ps1' -OutFile $env:PHA_NGU_AGY_INSTALLER"
            )
            powershell = ["powershell.exe", "-NoLogo", "-NoProfile", "-NonInteractive"]
            status = subprocess.call(
                [*powershell, "-Command", download],
                env={**os.environ, "PHA_NGU_AGY_INSTALLER": str(installer)},
            )
            if status:
                return status
            return subprocess.call([
                *powershell, "-ExecutionPolicy", "Bypass", "-File", str(installer),
                "--skip-path", "--skip-aliases",
            ])
    exe = agy_bin()
    if action == "reauth":
        status = subprocess.call([exe, "logout"])
        if status:
            return status
    return subprocess.call([exe, "login"])


def strip_verbatim_prefix(path):
    """Drop the Windows `\\\\?\\` (verbatim) prefix Rust's canonicalize adds; `file:` URIs cannot carry it."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    if text.startswith("\\\\?\\") or text.startswith("//?/"):
        return Path(text[4:])
    return Path(text)


def settings_db():
    explicit = os.environ.get("DUB_SETTINGS_DB")
    if explicit:
        return Path(explicit)
    work = os.environ.get("DUB_WORK_DIR")
    root = Path(work) if work else Path(__file__).resolve().parent.parent / "work"
    return root / "pha-ngu.sqlite3"


def stored_settings(path=None):
    """Read the `cloud_api` JSON row saved by the app, or {} when absent."""
    db_path = strip_verbatim_prefix(Path(path) if path else settings_db())
    if not db_path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
            row = db.execute("SELECT value FROM settings WHERE name=?", (SETTING_NAME,)).fetchone()
    except sqlite3.Error as exc:
        raise AgyError(f"Không đọc được cấu hình Antigravity CLI trong {db_path}: {exc}") from exc
    if not row:
        return {}
    try:
        data = json.loads(row[0])
    except ValueError as exc:
        raise AgyError("Cấu hình Antigravity CLI đã lưu không hợp lệ.") from exc
    return data if isinstance(data, dict) else {}


def _normalize_model(value):
    model = str(value or "").strip()
    if not model or model.lower() in LEGACY_MODELS:
        return DEFAULT_MODEL
    return model


def _normalize_concurrent(value):
    try:
        parsed = int(value) if value not in (None, "") else DEFAULT_MAX_CONCURRENT
    except (TypeError, ValueError):
        parsed = DEFAULT_MAX_CONCURRENT
    return max(MIN_CONCURRENT, min(MAX_CONCURRENT_LIMIT, parsed))


def load_settings(path=None):
    """Load saved settings from SQLite, then apply `DUB_AGY_*` / `DUB_CLOUD_*` env overrides."""
    data = dict(stored_settings(path)) if (path is not None or settings_db().is_file()) else {}
    model = (
        os.environ.get("DUB_AGY_MODEL")
        or os.environ.get("DUB_CLOUD_MODEL")
        or data.get("model")
        or DEFAULT_MODEL
    )
    max_concurrent = (
        os.environ.get("DUB_AGY_MAX_CONCURRENT")
        or os.environ.get("DUB_CLOUD_MAX_CONCURRENT")
        or data.get("max_concurrent")
        or DEFAULT_MAX_CONCURRENT
    )
    return {
        "format": "agy",
        "base_url": "local://agy",
        "api_key": "",
        "model": _normalize_model(model),
        "max_concurrent": _normalize_concurrent(max_concurrent),
        "extra_api_keys": [],
    }


def default_model():
    return load_settings()["model"]


def default_max_concurrent():
    return load_settings()["max_concurrent"]


def default_max_context_tokens():
    return _env_int(
        "DUB_AGY_MAX_CONTEXT_TOKENS",
        DEFAULT_MAX_CONTEXT_TOKENS,
        MIN_CONTEXT_TOKENS,
        MAX_CONTEXT_TOKENS,
    )


def _env_int(name, default, minimum=1, maximum=50):
    raw = os.environ.get(name)
    try:
        value = int(raw) if raw not in (None, "") else default
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _creation_flags():
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def parse_models_output(text):
    """Parse `agy models` stdout into a list of `(slug, label)` tuples."""
    models = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or line.lower().startswith("fetching ") or line.lower().startswith("error"):
            continue
        if "\t" in line:
            slug, label = line.split("\t", 1)
        else:
            parts = line.split(None, 1)
            if len(parts) < 2:
                continue
            slug, label = parts[0], parts[1]
        slug, label = slug.strip(), label.strip()
        if slug and " " not in slug:
            models.append((slug, label or slug))
    return models


def parse_usage_output(text):
    """Parse `agy usage` stdout into structured quota records."""
    items = []
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        match = USAGE_LINE_RE.match(line)
        if not match:
            continue
        items.append({
            "pool": match.group("pool").strip(),
            "label": match.group("label").strip(),
            "remaining_pct": float(match.group("pct")),
            "reset_at": (match.group("reset") or "").strip(),
        })
    return items


def list_models(timeout=30):
    """Return `[(slug, label), ...]` from `agy models`."""
    exe = agy_bin()
    try:
        proc = subprocess.run(
            [exe, "models"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_creation_flags(),
        )
    except FileNotFoundError as exc:
        raise AgyError("Chưa cài Antigravity CLI.", "missing_cli") from exc
    except (OSError, subprocess.SubprocessError) as exc:
        raise AgyError(f"Không chạy được `agy models` ({exe}): {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()[:300]
        raise AgyError("Không tải được danh sách model Antigravity.", failure_state(detail) or "check_error")
    models = parse_models_output(proc.stdout)
    if not models:
        raise AgyError("Không đọc được danh sách model từ `agy models`.")
    return models


def get_usage(timeout=30):
    """Return parsed quota items from `agy usage`."""
    exe = agy_bin()
    try:
        proc = subprocess.run(
            [exe, "usage"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            creationflags=_creation_flags(),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise AgyError(f"Không chạy được `agy usage` ({exe}): {exc}") from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()[:300]
        raise AgyError(f"`agy usage` lỗi ({proc.returncode}): {detail}")
    return parse_usage_output(proc.stdout)


USAGE_FIELDS = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cached_tokens",
    "thinking_tokens": "thinking_tokens",
    "total_tokens": "total_tokens",
}


def usage_delta(current, previous):
    """Return deltas for cumulative counters that were actually observed."""
    delta = {}
    for key in USAGE_FIELDS:
        value = current.get(key) if isinstance(current, dict) else None
        earlier = previous.get(key, 0) if previous else 0
        if type(value) is int and value >= earlier:
            delta[key] = value - earlier
    return delta


def context_size_from_usage(usage):
    """Estimate active prompt context size from a single `step_update.usage` or delta dict."""
    if not isinstance(usage, dict):
        return 0
    return (
        int(usage.get("input_tokens") or 0)
        + int(usage.get("cache_read_tokens") or 0)
        + int(usage.get("output_tokens") or 0)
    )


def _extract_image_bytes(part):
    """Return raw JPEG/image bytes from an OpenAI or Anthropic content block, or None."""
    if not isinstance(part, dict):
        return None
    kind = part.get("type")
    if kind == "image_url":
        url = (part.get("image_url") or {}).get("url") or ""
        match = IMAGE_DATA_RE.match(url.strip())
        if match:
            return base64.b64decode(match.group(1))
    elif kind == "image":
        src = part.get("source") or {}
        if src.get("data"):
            return base64.b64decode(src["data"])
    return None


def _load_font(size):
    from PIL import ImageFont
    candidates = [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\consola.ttf",
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def build_contact_sheet(panels, cols=3, rows=2, panel_width=640):
    """Pack `[(label, image_bytes), ...]` into one labeled JPEG contact sheet."""
    from PIL import Image, ImageDraw

    if not panels:
        raise ValueError("panels must not be empty")
    decoded = []
    for label, raw in panels:
        img = Image.open(BytesIO(raw)).convert("RGB")
        if img.width > panel_width:
            ratio = panel_width / float(img.width)
            img = img.resize((panel_width, max(1, int(round(img.height * ratio)))), Image.Resampling.LANCZOS)
        decoded.append((str(label), img))

    cell_w = max(img.width for _, img in decoded)
    cell_h = max(img.height for _, img in decoded)
    used_cols = min(cols, len(decoded))
    used_rows = (len(decoded) + used_cols - 1) // used_cols
    canvas = Image.new("RGB", (used_cols * cell_w, used_rows * cell_h), (18, 18, 18))
    draw = ImageDraw.Draw(canvas)
    font = _load_font(max(18, cell_h // 14))

    for idx, (label, img) in enumerate(decoded):
        r, c = divmod(idx, used_cols)
        x0, y0 = c * cell_w, r * cell_h
        canvas.paste(img, (x0, y0))
        if label:
            badge_w = min(cell_w, max(64, int(len(label) * (cell_h // 18) + 20)))
            badge_h = max(28, cell_h // 10)
            draw.rectangle([x0, y0, x0 + badge_w, y0 + badge_h], fill=(0, 0, 0))
            draw.text((x0 + 8, y0 + 3), label, fill=(255, 224, 64), font=font)

    out = BytesIO()
    canvas.save(out, format="JPEG", quality=84, optimize=True)
    return out.getvalue()


def prepare_multimodal_prompt(system, parts, workspace):
    """Materialize base64 images into `workspace` (packing line frames into contact sheets)
    and return `(prompt_text, created_files)`.
    """
    cols = _env_int("DUB_AGY_GRID_COLS", 3, 1, 4)
    rows = _env_int("DUB_AGY_GRID_ROWS", 2, 1, 4)
    panel_width = _env_int("DUB_AGY_PANEL_WIDTH", 640, 320, 1024)
    max_per_sheet = cols * rows

    ws = Path(workspace)
    created = []
    text_sections = []
    frame_buffer = []
    sheet_idx = 0
    standalone_idx = 0
    pending_text = None

    def flush_frames():
        nonlocal sheet_idx
        while frame_buffer:
            chunk = frame_buffer[:max_per_sheet]
            del frame_buffer[:max_per_sheet]
            sheet_idx += 1
            filename = f"grid_{sheet_idx:02d}.jpg"
            raw = build_contact_sheet(
                [(f"#{num}", data) for num, _, data in chunk],
                cols=cols,
                rows=rows,
                panel_width=panel_width,
            )
            path = ws / filename
            path.write_bytes(raw)
            created.append(path)
            labels = ", ".join(f"#{num}" for num, _, _ in chunk)
            lines_desc = "\n".join(txt for _, txt, _ in chunk)
            text_sections.append(
                f"[Contact sheet `{filename}` (read-left-to-right, top-to-bottom): panels {labels}]\n{lines_desc}"
            )

    def flush_pending_text():
        nonlocal pending_text
        if pending_text:
            text_sections.append(pending_text)
            pending_text = None

    for part in parts:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "text":
            txt = str(part.get("text") or "").strip()
            if not txt:
                continue
            if LINE_NUM_RE.match(txt):
                flush_pending_text()
                pending_text = txt
            else:
                flush_pending_text()
                flush_frames()
                text_sections.append(txt)
        else:
            raw = _extract_image_bytes(part)
            if raw is None:
                continue
            line_match = LINE_NUM_RE.match(pending_text or "")
            if line_match:
                frame_buffer.append((line_match.group(1), pending_text, raw))
                pending_text = None
                if len(frame_buffer) >= max_per_sheet:
                    flush_frames()
            else:
                flush_pending_text()
                flush_frames()
                standalone_idx += 1
                filename = f"ref_{standalone_idx:02d}.jpg"
                path = ws / filename
                path.write_bytes(raw)
                created.append(path)
                text_sections.append(f"[Reference image `{filename}`]")

    flush_pending_text()
    flush_frames()

    file_list = ", ".join(f"`{p.name}`" for p in created)
    preamble = (
        "=== SYSTEM INSTRUCTIONS ===\n"
        f"{system.strip()}\n\n"
        "=== TOOL INSTRUCTIONS ===\n"
        f"Before answering, read every image file in the current directory using your file-reading tool: {file_list}. "
        "You may read multiple images in parallel. Do NOT run shell commands, do NOT modify files, and do NOT explain your reasoning. "
        "Each contact sheet panel has a yellow `#<number>` label matching its subtitle line below. "
        "After inspecting all images, output ONLY the requested lines.\n\n"
        "=== TASK ===\n"
    )
    return preamble + "\n\n".join(text_sections), created


def prepare_text_prompt(system, user, json_mode=False):
    extra = "\nRespond with a single valid JSON object only (no markdown fences, no commentary)." if json_mode else ""
    return (
        "=== SYSTEM INSTRUCTIONS ===\n"
        f"{system.strip()}\n"
        "IMPORTANT: Do NOT call any tools, do NOT read or write files, and do NOT run commands. "
        "Treat this turn independently from any earlier unrelated prompt unless explicitly referenced inside the task."
        f"{extra}\n\n"
        "=== TASK ===\n"
        f"{str(user).strip()}"
    )


TURN_RULES = (
    "Khi dịch hoặc rà thoại, trước khi ghi hãy đối chiếu nguồn, Bible và cả lượt liền trước/sau. "
    "Tách người nói, người nghe và người được nhắc. Xưng theo quan hệ với người nghe, "
    "không theo người thứ ba. Phân biệt lời tự xưng mạnh với quan hệ ruột thịt. "
    "Sau câu hỏi, thử đọc cả cụm tiếp theo từ góc người được hỏi, kể cả khi họ nhắc lại điều kiện "
    "rồi hỏi tu từ. So với khả năng người cũ nói tiếp, tự hỏi hoặc độc thoại. "
    "Không tự đảo vai theo dấu hỏi. Nếu chưa rõ đáp hay nghĩ thầm, ghi ? ở ô người nghe "
    "dù biết người vừa hỏi. Giữ ? cho từng vai chưa rõ, dùng lời trung tính khi thiếu căn cứ. "
    "Kiểm lại chủ thể, phủ định, số, sắc thái và mạch câu sau sửa. Giữ nguyên câu đúng."
)


def install_dialogue_rules(workspace):
    with (workspace / "AGENTS.md").open("x", encoding="utf8") as file:
        file.write(TURN_RULES + "\n")


class AgySession:
    """One persistent `agy --input-format stream-json --output-format stream-json` process.

    Automatically recycles when the active context length reaches `max_context_tokens`
    (default 200,000 tokens) instead of after a fixed turn count.
    """

    def __init__(self, model, max_context_tokens=DEFAULT_MAX_CONTEXT_TOKENS, executable=None):
        self.model = model
        self.max_context_tokens = int(max_context_tokens or DEFAULT_MAX_CONTEXT_TOKENS)
        self.executable = executable or agy_bin()
        self.workspace = Path(tempfile.mkdtemp(prefix="pha-ngu-agy-"))
        install_dialogue_rules(self.workspace)
        self.proc = None
        self.turns = 0
        self.last_context_tokens = 0
        self.prev_usage = {}
        self.prev_usage_turns = {}
        self.previous_text_policy = None
        self.conversation_id = ""
        self._stderr_lines = []
        self._stderr_thread = None
        self._turn_thread = None
        self._lock = threading.Lock()
        self._closed = False

    def _start(self):
        if self.proc is not None and self.proc.poll() is None:
            return
        self._terminate_proc()
        self.turns = 0
        self.last_context_tokens = 0
        self.prev_usage = {}
        self.prev_usage_turns = {}
        self.previous_text_policy = None
        self.conversation_id = ""
        self._stderr_lines = []
        cmd = [
            self.executable,
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--model", self.model,
            "--disable-slash-commands",
            "--mode", "auto",
        ]
        try:
            self.proc = subprocess.Popen(
                cmd,
                cwd=str(self.workspace),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
                creationflags=_creation_flags(),
            )
        except FileNotFoundError as exc:
            raise AgyError("Chưa cài Antigravity CLI.", "missing_cli") from exc
        except OSError as exc:
            raise AgyError(f"Không khởi động được `{self.executable}`: {exc}") from exc

        def drain_stderr(stream, buf):
            try:
                for line in stream:
                    buf.append(line.rstrip("\r\n"))
                    if len(buf) > 80:
                        del buf[:40]
            except OSError:
                pass

        self._stderr_thread = threading.Thread(
            target=drain_stderr, args=(self.proc.stderr, self._stderr_lines), daemon=True
        )
        self._stderr_thread.start()

    def _terminate_proc(self):
        proc = self.proc
        self.proc = None
        if proc is None:
            return
        turn = self._turn_thread
        stderr = self._stderr_thread
        if turn is None or not turn.is_alive():
            try:
                proc.stdin.close()
            except OSError:
                pass
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=3)
            except (OSError, subprocess.SubprocessError):
                try:
                    proc.kill()
                    proc.wait(timeout=2)
                except (OSError, subprocess.SubprocessError):
                    pass
        for thread, streams in ((turn, (proc.stdin, proc.stdout)), (stderr, (proc.stderr,))):
            if thread is not None:
                thread.join(timeout=0.5)
                if thread.is_alive():
                    continue
            for stream in streams:
                try:
                    stream.close()
                except OSError:
                    pass
        self._turn_thread = None
        self._stderr_thread = None

    def close(self):
        with self._lock:
            self._closed = True
            self._terminate_proc()
            shutil.rmtree(self.workspace, ignore_errors=True)

    def send_turn(self, prompt_text, timeout=DEFAULT_TIMEOUT, *, text_task=None):
        """Send one prompt turn and return `(response_text, delta_usage, meta)`."""
        with self._lock:
            if self._closed:
                raise AgyError("Phiên agy đã đóng.")
            recycled = False
            if self.proc is not None and self.last_context_tokens >= self.max_context_tokens:
                self._terminate_proc()
                recycled = True
            timing.mark("spawn_begin")
            self._start()
            policy = (text_task[0].strip(), text_task[2]) if text_task is not None else None
            expected_conversation = self.conversation_id
            reused_policy = bool(expected_conversation and policy is not None and policy == self.previous_text_policy)
            if reused_policy:
                prompt_text = prepare_text_prompt(
                    "Apply the full translation policy previously supplied in this conversation to this task.",
                    text_task[1], text_task[2],
                )
            timing.mark("spawn_end")
            proc = self.proc
            payload = json.dumps({"event": "user", "message": {"content": prompt_text}}, ensure_ascii=False)
            started = time.monotonic()

            result_holder = {}
            read_done = threading.Event()

            def exchange():
                try:
                    proc.stdin.write(payload + "\n")
                    proc.stdin.flush()
                    result_holder["sent"] = timing.perf_counter()
                    while True:
                        line = proc.stdout.readline()
                        if not line:
                            result_holder["error"] = "EOF"
                            break
                        raw = line.strip()
                        if not raw:
                            continue
                        try:
                            event = json.loads(raw)
                        except ValueError:
                            continue
                        etype = event.get("event")
                        if etype == "init":
                            result_holder["init"] = timing.perf_counter()
                            result_holder["conversation_id"] = str(event.get("conversation_id") or "")
                        elif etype == "step_update":
                            result_holder.setdefault("first_step", timing.perf_counter())
                            step = event.get("step_update") or {}
                            if os.getenv("DUB_AGY_AUDIT_STEPS") == "1":
                                result_holder.setdefault("step_types", set()).add(str(step.get("step_type") or ""))
                            if (
                                step.get("step_type") == "agent_response"
                                and step.get("state") == "DONE"
                                and step.get("usage")
                            ):
                                result_holder["step_context_tokens"] = context_size_from_usage(step["usage"])
                        elif etype == "result":
                            result_holder["received"] = timing.perf_counter()
                            result_holder["result"] = event.get("result") or {}
                            break
                except OSError as exc:
                    result_holder["error"] = str(exc)
                finally:
                    read_done.set()

            turn = threading.Thread(target=exchange, daemon=True)
            self._turn_thread = turn
            turn.start()
            done = read_done.wait(timeout=timeout)
            timing.exchange_marks(result_holder)
            if not done:
                self._terminate_proc()
                raise AgyError(f"agy quá thời gian chờ ({timeout}s).")
            turn.join()

            if "result" not in result_holder:
                stderr_tail = " | ".join(self._stderr_lines[-6:])
                self._terminate_proc()
                detail = result_holder.get("error") or "không nhận được event result"
                raise AgyError(f"agy dừng bất thường ({detail}). {stderr_tail}".strip())

            res = result_holder["result"]
            status = str(res.get("status") or "").upper()
            elapsed = time.monotonic() - started
            conversation = str(res.get("conversation_id") or result_holder.get("conversation_id") or "")
            changed_conversation = bool(expected_conversation and conversation and conversation != expected_conversation)
            if changed_conversation:
                self.turns = 0
                self.prev_usage.clear()
                self.prev_usage_turns.clear()
                self.last_context_tokens = 0
            if conversation:
                self.conversation_id = conversation
            policy_reset = reused_policy and conversation != expected_conversation
            cum_usage = res.get("usage") or {}
            delta = usage_delta(cum_usage, self.prev_usage) if conversation else {}
            self.turns += 1
            usage_span_turns = {}
            for key in delta:
                usage_span_turns[USAGE_FIELDS[key]] = self.turns - self.prev_usage_turns.get(key, 0)
                self.prev_usage[key] = cum_usage[key]
                self.prev_usage_turns[key] = self.turns
            step_ctx = int(result_holder.get("step_context_tokens") or 0)
            self.last_context_tokens = step_ctx if step_ctx > 0 else max(
                self.last_context_tokens, context_size_from_usage(delta))
            meta = {
                "status": status,
                "conversation_id": conversation,
                "num_turns": int(res.get("num_turns") or self.turns),
                "session_turn": self.turns,
                "context_tokens": self.last_context_tokens,
                "recycled": recycled,
                "elapsed_s": elapsed,
                "error": str(res.get("error") or ""),
                "usage_span_turns": usage_span_turns,
                "prompt_chars": len(prompt_text),
                "reused_text_policy": reused_policy,
                "policy_reset": policy_reset,
                **({"step_types": sorted(result_holder.get("step_types", set()))}
                   if os.getenv("DUB_AGY_AUDIT_STEPS") == "1" else {}),
            }
            if status != "SUCCESS":
                stderr_tail = " | ".join(self._stderr_lines[-4:])
                self._terminate_proc()
                raise AgyError(f"agy trả về trạng thái {status}: {meta['error'] or stderr_tail}")
            if policy_reset:
                self._terminate_proc()
                return "", delta, meta
            self.previous_text_policy = policy if conversation else None
            return str(res.get("response") or ""), delta, meta


def request_log_path():
    explicit = os.environ.get("DUB_CLOUD_LOG")
    if explicit:
        return Path(explicit)
    db = os.environ.get("DUB_SETTINGS_DB")
    if db:
        return Path(db).parent / "cloud-requests.jsonl"
    work = os.environ.get("DUB_WORK_DIR")
    root = Path(work) if work else Path(__file__).resolve().parent.parent / "work"
    return root / "cloud-requests.jsonl"


class AgyClient:
    """Drop-in translation client powered exclusively by Antigravity CLI (`agy`)."""

    def __init__(self, config=None, model=None, max_concurrent=None, max_context_tokens=None, executable=None):
        loaded = load_settings() if config is None else dict(config)
        self.executable = executable or agy_bin()
        selected_model = _normalize_model(model or loaded.get("model") or DEFAULT_MODEL)
        concurrency = _normalize_concurrent(
            max_concurrent if max_concurrent is not None else loaded.get("max_concurrent")
        )
        self.config = {
            "format": "agy",
            "base_url": "local://agy",
            "api_key": "",
            "model": selected_model,
            "max_concurrent": concurrency,
            "extra_api_keys": [],
        }
        self._max_concurrent = concurrency
        self._max_context_tokens = int(max_context_tokens or default_max_context_tokens())
        self.reasoning = "medium"
        self.reasoning_param = False
        self.lock = threading.Lock()
        self._failure = None
        self.usage = {
            "requests": 0,
            **dict.fromkeys(USAGE_FIELDS.values()),
            "seconds": 0.0,
            "retries": 0,
        }
        self._semaphore = threading.Semaphore(concurrency)
        self._pools = {"text": queue.Queue(), "vision": queue.Queue()}
        self._all_sessions = []
        self._sessions_lock = threading.Lock()
        atexit.register(self.close)

    @property
    def model(self):
        return self.config["model"]

    @property
    def format(self):
        return "agy"

    @property
    def max_concurrent(self):
        return self._max_concurrent

    @property
    def max_context_tokens(self):
        return self._max_context_tokens

    def _acquire_session(self, pool_name):
        q = self._pools[pool_name]
        try:
            return q.get_nowait()
        except queue.Empty:
            session = AgySession(
                self.model,
                max_context_tokens=self._max_context_tokens,
                executable=self.executable,
            )
            with self._sessions_lock:
                self._all_sessions.append(session)
            return session

    def _release_session(self, pool_name, session, keep=True):
        if keep:
            self._pools[pool_name].put(session)
        else:
            session.close()
            with self._sessions_lock:
                try:
                    self._all_sessions.remove(session)
                except ValueError:
                    pass

    def close(self):
        with self._sessions_lock:
            sessions = list(self._all_sessions)
            self._all_sessions.clear()
        for session in sessions:
            session.close()

    def _record(self, tag=None, **event):
        try:
            event = {**(tag or {}), **event}
            event = {"t": datetime.now(LOCAL_TZ).isoformat(timespec="milliseconds"), "pid": os.getpid(), **event}
            if os.environ.get("DUB_CLOUD_LOG_LABEL"):
                event["run"] = os.environ["DUB_CLOUD_LOG_LABEL"]
            folder = os.environ.get("DUB_JOB_METRICS")
            if folder:
                fields = (
                    "t", "kind", "model", "ok", "attempt", "ms",
                    "queue_ms", "wall_ms",
                    "input_tokens", "output_tokens", "cached_tokens", "thinking_tokens",
                    "total_tokens", "context_tokens", "usage_reported",
                    "usage_span_turns",
                    "reused_text_policy",
                    "policy_reset",
                )
                sample = {k: event[k] for k in fields if k in event}
                sample.update(stage=os.environ.get("DUB_JOB_STAGE"), format="agy")
                try:
                    with self.lock, (Path(folder) / "cloud-usage.jsonl").open("a", encoding="utf8") as handle:
                        handle.write(json.dumps(sample) + "\n")
                except OSError:
                    pass
            log_path = request_log_path()
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with self.lock, log_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass

    def run_autonomous_task(self, root, workspace, goal, *, timeout=DEFAULT_TIMEOUT,
                            stop_root=None, require_draft=False, agent_led=False, rules=None):
        """Explicit full-permission, single-task mode only. Never reuse a chat session."""
        from agy_autonomous import check_stop, run_task

        deadline = time.monotonic() + timeout
        while True:
            check_stop(Path(root))
            if stop_root is not None:
                check_stop(stop_root)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Autonomous task queue timeout")
            if self._semaphore.acquire(timeout=min(remaining, 0.25)):
                break
        try:
            result = run_task(root, workspace, goal, executable=self.executable,
                              model=self.model, timeout=timeout if agent_led else deadline - time.monotonic(),
                              stop_root=stop_root, require_draft=require_draft, agent_led=agent_led, rules=rules)
            elapsed = time.monotonic() - (deadline - timeout)
            usage = result.get("usage") or {}
            observed = {field: usage[k] for k, field in USAGE_FIELDS.items() if k in usage}
            with self.lock:
                self.usage["requests"] += 1
                self.usage["seconds"] += elapsed
                for key, value in observed.items():
                    self.usage[key] = (self.usage[key] or 0) + value
            self._record(kind="autonomous", model=self.model, ok=True, attempt=1,
                         ms=round(elapsed * 1000), usage_reported=bool(observed), **observed)
            return result
        except Exception:
            self._record(kind="autonomous", model=self.model, ok=False, attempt=1,
                         ms=round((time.monotonic() - (deadline - timeout)) * 1000))
            raise
        finally:
            self._semaphore.release()

    def chat(self, system, user, max_tokens=4096, temperature=0.2, json_mode=False,
             timeout=DEFAULT_TIMEOUT, attempts=DEFAULT_ATTEMPTS, reasoning=None, tag=None):
        """Send one prompt (text or multimodal list) through `agy` CLI; returns `(text, truncated)`."""
        is_multimodal = isinstance(user, list)
        pool_name = "vision" if is_multimodal else "text"
        eff_timeout = timeout or DEFAULT_TIMEOUT
        eff_attempts = max(1, min(attempts or DEFAULT_ATTEMPTS, 4))
        last_err = None

        request_id = timing.uuid4().hex
        for attempt in range(eff_attempts):
            timing.begin(tag, attempt + 1, request_id)
            success = False
            began = datetime.now(LOCAL_TZ)
            started = time.monotonic()
            session = None
            created_files = []
            keep_session = True
            queue_ms = None
            discarded = None
            try:
                with self._semaphore:
                    timing.mark("admitted")
                    queue_ms = round((time.monotonic() - started) * 1000)
                    with self.lock:
                        if self._failure:
                            raise AgyError("", self._failure)
                    try:
                        session = self._acquire_session(pool_name)
                        if is_multimodal:
                            prompt_text, created_files = prepare_multimodal_prompt(system, user, session.workspace)
                        else:
                            prompt_text = prepare_text_prompt(system, user, json_mode=json_mode)
                        timing.mark("prepared")
                        reuse_policy = (not is_multimodal and os.environ.get("DUB_AGY_REUSE_TEXT_POLICY") == "1"
                                        and (tag or {}).get("kind") in {"main", "review", "fix", "label"})
                        if reuse_policy:
                            text, delta, meta = session.send_turn(prompt_text, timeout=eff_timeout,
                                                                  text_task=(system, user, json_mode))
                        else:
                            text, delta, meta = session.send_turn(prompt_text, timeout=eff_timeout)
                        if meta.get("policy_reset"):
                            discarded = (delta, meta)
                            raise AgyError("AGY đã đổi hoặc không xác nhận phiên; gửi lại với đầy đủ hướng dẫn.")
                    except AgyError as exc:
                        if exc.state:
                            with self.lock:
                                self._failure = exc.state
                        raise
                    finally:
                        for path in created_files:
                            try:
                                path.unlink(missing_ok=True)
                            except OSError:
                                pass
                        created_files = []
                elapsed = time.monotonic() - started
                observed = {USAGE_FIELDS[key]: value for key, value in delta.items()}
                self._record(
                    provider="agy",
                    status=200,
                    ok=True,
                    attempt=attempt + 1,
                    retries=attempt,
                    t_start=began.isoformat(timespec="milliseconds"),
                    ms=round(meta["elapsed_s"] * 1000),
                    queue_ms=queue_ms,
                    wall_ms=round(elapsed * 1000),
                    model=self.model,
                    **observed,
                    context_tokens=meta.get("context_tokens", 0),
                    recycled=meta.get("recycled", False),
                    usage_reported=bool(observed),
                    usage_span_turns=meta.get("usage_span_turns"),
                    conversation_id=meta["conversation_id"],
                    session_turn=meta["session_turn"],
                    pool=pool_name,
                    truncated=False,
                    answer_chars=len(text),
                    prompt_chars=meta.get("prompt_chars", len(prompt_text)),
                    **({"step_types": meta["step_types"]} if "step_types" in meta else {}),
                    reused_text_policy=meta.get("reused_text_policy", False),
                    tag=tag,
                )
                with self.lock:
                    self.usage["requests"] += 1
                    for key, value in observed.items():
                        self.usage[key] = (self.usage[key] or 0) + value
                    self.usage["seconds"] += elapsed
                trace = os.environ.get("DUB_CLOUD_TRACE")
                if trace:
                    with self.lock, open(trace, "a", encoding="utf-8") as handle:
                        handle.write(json.dumps({
                            "provider": "agy",
                            "tag": tag,
                            "conversation_id": meta["conversation_id"],
                            "session_turn": meta["session_turn"],
                            "context_tokens": meta.get("context_tokens", 0),
                            "pool": pool_name,
                            "prompt_chars": meta.get("prompt_chars", len(prompt_text)),
                            "answer": text,
                            "usage": delta,
                            "seconds": round(elapsed, 2),
                        }, ensure_ascii=False) + "\n")
                success = True
                return text, False
            except AgyError as exc:
                keep_session = False
                last_err = str(exc)
                elapsed = time.monotonic() - started
                observed = {}
                policy_meta = {}
                if discarded is not None:
                    delta, meta = discarded
                    observed = {USAGE_FIELDS[key]: value for key, value in delta.items()}
                    policy_meta = {"policy_reset": True, "reused_text_policy": True,
                                   "usage_reported": bool(observed),
                                   "usage_span_turns": meta["usage_span_turns"],
                                   "ms": round(meta["elapsed_s"] * 1000),
                                   "prompt_chars": meta["prompt_chars"],
                                   "conversation_id": meta["conversation_id"]}
                    with self.lock:
                        for key, value in observed.items():
                            self.usage[key] = (self.usage[key] or 0) + value
                self._record(
                    provider="agy",
                    status="error",
                    ok=False,
                    attempt=attempt + 1,
                    retries=attempt,
                    t_start=began.isoformat(timespec="milliseconds"),
                    queue_ms=queue_ms,
                    wall_ms=round(elapsed * 1000),
                    model=self.model,
                    pool=pool_name,
                    body=last_err[:1000],
                    **observed,
                    **policy_meta,
                    tag=tag,
                )
                if exc.state:
                    raise exc from None
                with self.lock:
                    self.usage["retries"] += 1
                if attempt + 1 < eff_attempts:
                    timing.mark("retry_begin")
                    time.sleep(min(10, 2 ** attempt))
                    timing.mark("retry_end")
            finally:
                if session is not None:
                    self._release_session(pool_name, session, keep=keep_session)
                timing.finish(success)
        raise AgyError(f"Dịch qua Antigravity CLI (agy) thất bại sau {eff_attempts} lần thử: {last_err}")

    def list_models(self, timeout=30):
        return [slug for slug, _ in list_models(timeout=timeout)]


def check(output):
    """Worker `cloud-check`: list `agy` models, read quota, and probe chat only for the chat route."""
    from common import write_json
    report = {
        "ok": False,
        "state": "check_error",
        "format": "agy",
        "models": [],
        "model_labels": [],
        "usage": [],
        "selected_model": default_model(),
        "message": "",
        "timing_ms": {},
    }
    started_check = time.monotonic()

    def measure(phase, operation, *args, **kwargs):
        started = time.monotonic()
        try:
            return operation(*args, **kwargs)
        finally:
            report["timing_ms"][phase] = round((time.monotonic() - started) * 1000)

    client = None
    try:
        measure("auth", authentication_status)
        models = measure("models", list_models, timeout=30)
        report["models"] = [slug for slug, _ in models]
        report["model_labels"] = [[slug, label] for slug, label in models]
        try:
            usage = measure("quota", get_usage, timeout=30)
        except AgyError:
            usage = []
        report["usage"] = usage

        selected = report["selected_model"]
        if selected not in report["models"]:
            report["state"] = "model_error"
            report["message"] = (
                f"Model `{selected}` không có trong danh sách `agy models` hiện tại. "
                "Hãy chọn một model khác trong Cài đặt."
            )
            return

        if os.environ.get("DUB_TRANSLATION_MODE") == "autonomous":
            if selected.startswith("gemini-") and any(
                    item["remaining_pct"] <= 0 and item["pool"].lower() == "gemini models" for item in usage):
                report.update(state="quota_exhausted", message=AGY_MESSAGES["quota_exhausted"])
                return
            report.update(ok=True, state="ready", message=f"Antigravity CLI ({selected}) đã đăng nhập.")
            return
        client = AgyClient(model=selected)
        started = time.monotonic()
        text, _ = measure("probe", client.chat,
            "Reply with one Vietnamese word only.",
            "你好",
            timeout=60,
            attempts=1,
            tag={"kind": "probe"},
        )
        ok = bool(text.strip())
        report["ok"] = ok
        report["state"] = "ready" if ok else "model_error"
        quota_hint = ""
        for item in usage:
            if "gemini" in item["pool"].lower() and "five hour" in item["label"].lower():
                quota_hint = f" (5h còn {item['remaining_pct']:.0f}%)"
                break
        report["message"] = (
            f"Sẵn sàng: Antigravity CLI ({client.model}) — {time.monotonic() - started:.1f} giây{quota_hint}."
            if ok else "Antigravity CLI (agy) trả lời rỗng."
        )
    except AgyError as exc:
        report["state"] = exc.state or ("model_error" if client is not None else "check_error")
        report["message"] = AGY_MESSAGES[report["state"]]
    finally:
        if client is not None:
            client.close()
        report["timing_ms"]["total"] = round((time.monotonic() - started_check) * 1000)
        write_json(output, report)
