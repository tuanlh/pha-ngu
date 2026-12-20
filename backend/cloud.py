"""Cloud LLM client for translation, Film Bible and description (OpenAI-compatible or Anthropic Messages).

The app saves the API settings in its SQLite database (`settings` row `cloud_api`, in work/pha-ngu.sqlite3,
outside Git) after checking that the API answers. DUB_SETTINGS_DB names another database; DUB_CLOUD_BASE_URL,
DUB_CLOUD_API_KEY, DUB_CLOUD_MODEL, DUB_CLOUD_FORMAT and DUB_CLOUD_MAX_CONCURRENT override single fields (the app
uses them to check settings before saving). DUB_CLOUD_EXTRA_API_KEYS (comma separated, environment only, never saved)
adds more keys for the same endpoint: each key gets its own `max_concurrent` slots, so N keys run N times as many
requests at once while no key ever exceeds its own limit. A reasoning model thinks before it translates (DUB_CLOUD_REASONING =
none, low, medium or high; default low: in blind tests close to high in quality with about 40% fewer tokens). The film bible,
the description, checks and probes never think. The format is detected (OpenAI Chat Completions or Anthropic
Messages) when it is "auto". The key is never logged.

Every request holds one of N machine-wide slots (lock files beside the database), so all processes together
never send more than `max_concurrent` requests per key at the same time.
"""

from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import random
import sqlite3
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener, getproxies_environment

FORMATS = ("openai", "anthropic")
DEFAULT_MODEL = "deepseek-v4.1-flash"
DEFAULT_MAX_CONCURRENT = 8
MAX_CONCURRENT_LIMIT = 500
ANTHROPIC_VERSION = "2023-06-01"
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}
ATTEMPTS = 6
SETTING_NAME = "cloud_api"
REASONING = ("none", "low", "medium", "high")
DEFAULT_REASONING = "low"
# Thinking tokens count against max_tokens (OpenAI) or need their own budget (Anthropic).
THINKING_BUDGET = {"low": 4096, "medium": 12288, "high": 24576}


def reasoning_effort():
    value = (os.environ.get("DUB_CLOUD_REASONING") or DEFAULT_REASONING).strip().lower()
    if value not in REASONING:
        raise CloudError(f"DUB_CLOUD_REASONING phải là một trong {', '.join(REASONING)}.")
    return value


class CloudError(RuntimeError):
    """A cloud request failed in a way the user can act on (missing settings, bad key, quota)."""


def settings_db():
    explicit = os.environ.get("DUB_SETTINGS_DB")
    if explicit:
        return Path(explicit)
    work = os.environ.get("DUB_WORK_DIR")
    root = Path(work) if work else Path(__file__).resolve().parent.parent / "work"
    return root / "pha-ngu.sqlite3"


def strip_verbatim_prefix(path):
    """Drop the Windows `\\\\?\\` (verbatim) prefix Rust's canonicalize adds; `file:` URIs cannot carry it."""
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        return Path("\\\\" + text[8:])
    if text.startswith("\\\\?\\") or text.startswith("//?/"):
        return Path(text[4:])
    return Path(text)


def stored_settings(path=None):
    """The `cloud_api` JSON the app saved, or {} when there is none."""
    path = Path(path) if path else settings_db()
    path = strip_verbatim_prefix(path)
    if not path.is_file():
        return {}
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True, timeout=5)) as db:
            row = db.execute("SELECT value FROM settings WHERE name=?", (SETTING_NAME,)).fetchone()
    except sqlite3.Error as exc:
        raise CloudError(f"Không đọc được cấu hình dịch cloud trong {path}: {exc}") from exc
    if not row:
        return {}
    try:
        data = json.loads(row[0])
    except ValueError as exc:
        raise CloudError("Cấu hình dịch cloud đã lưu không hợp lệ.") from exc
    return data if isinstance(data, dict) else {}


def extra_keys(text, primary=""):
    """Comma separated extra API keys, without blanks, repeats or the primary key."""
    keys = []
    for key in str(text or "").split(","):
        key = key.strip()
        if key and key != str(primary or "").strip() and key not in keys:
            keys.append(key)
    return keys


def load_config(path=None):
    """The saved settings, then non-empty DUB_CLOUD_* environment overrides."""
    data = dict(stored_settings(path))
    for field, env in (("base_url", "DUB_CLOUD_BASE_URL"), ("api_key", "DUB_CLOUD_API_KEY"),
                       ("model", "DUB_CLOUD_MODEL"), ("format", "DUB_CLOUD_FORMAT"),
                       ("max_concurrent", "DUB_CLOUD_MAX_CONCURRENT")):
        if os.environ.get(env):
            data[field] = os.environ[env]
    config = {
        "format": str(data.get("format") or "auto").strip().lower(),
        "base_url": str(data.get("base_url") or "").strip().rstrip("/"),
        "api_key": str(data.get("api_key") or "").strip(),
        "model": str(data.get("model") or DEFAULT_MODEL).strip(),
        "max_concurrent": DEFAULT_MAX_CONCURRENT,
        "extra_api_keys": extra_keys(os.environ.get("DUB_CLOUD_EXTRA_API_KEYS", ""), data.get("api_key")),
    }
    try:
        config["max_concurrent"] = max(1, min(MAX_CONCURRENT_LIMIT, int(data.get("max_concurrent") or DEFAULT_MAX_CONCURRENT)))
    except (TypeError, ValueError):
        pass
    if config["format"] not in FORMATS + ("auto",):
        raise CloudError(f"Định dạng API không hỗ trợ: {config['format']} (openai, anthropic hoặc auto).")
    return config


def require_config(config=None):
    config = config or load_config()
    missing = [label for field, label in (("base_url", "Base URL"), ("api_key", "API key"), ("model", "model"))
               if not config.get(field)]
    if missing:
        raise CloudError("Chưa cấu hình dịch cloud (" + ", ".join(missing) + "). Mở File → Cài đặt để nhập.")
    return config


def endpoint(base_url, path):
    """Join a base URL with an API path; a base that already ends in /v1 is not given a second one."""
    base = base_url.rstrip("/")
    if base.endswith("/v1") and path.startswith("/v1/"):
        path = path[3:]
    return base + path


LOCAL_TZ = timezone(timedelta(hours=7))
HEADERS_KEPT = ("date", "content-type", "content-length", "server", "via", "retry-after", "cf-ray", "request-id",
                "age", "cache-control")
HEADER_PREFIXES = ("x-", "cf-", "anthropic-", "openai-")  # request ids, rate limits, proxy and upstream hints


def kept_headers(headers):
    """The response headers worth showing the provider (never a credential)."""
    try:
        items = headers.items()
    except AttributeError:
        return {}
    return {k.lower(): v for k, v in items
            if (k.lower() in HEADERS_KEPT or k.lower().startswith(HEADER_PREFIXES))
            and not any(word in k.lower() for word in ("key", "token", "auth", "cookie", "secret"))
            or k.lower().startswith("x-ratelimit")}
_inflight = {"count": 0}
_inflight_lock = threading.Lock()


def _trace_content(user):
    """The user message for DUB_CLOUD_TRACE with each image's base64 replaced by its size and hash, so a request with
    images stays readable and the trace stays small (the frame file is found again by its hash or the row before it)."""
    if not isinstance(user, list):
        return user
    import hashlib

    def short(data):
        raw = data.split(",", 1)[-1]
        return f"<image {len(raw) * 3 // 4} bytes sha1:{hashlib.sha1(raw.encode()).hexdigest()[:12]}>"

    parts = []
    for part in user:
        if part.get("type") == "image_url":
            parts.append({"type": "image_url", "image_url": short(part["image_url"]["url"])})
        elif part.get("type") == "image" and isinstance(part.get("source"), dict) and part["source"].get("data"):
            parts.append({"type": "image", "source": short(part["source"]["data"])})
        else:
            parts.append(part)
    return parts


def request_log_path():
    """One JSON line per request (status, key suffix, slot, concurrency, latency; never the prompt or a whole key)."""
    explicit = os.environ.get("DUB_CLOUD_LOG")
    return Path(explicit) if explicit else settings_db().parent / "cloud-requests.jsonl"


def _bare_bad_request(detail):
    """True for an error body whose only message is `Bad Request`."""
    try:
        error = json.loads(detail).get("error")
    except (ValueError, AttributeError):
        return False
    message = error.get("message") if isinstance(error, dict) else error
    return isinstance(message, str) and message.strip().lower() == "bad request"


class SlotLock:
    """At most `count` holders machine-wide, using one OS lock file per slot."""

    def __init__(self, count, directory=None):
        self.count = count
        self.directory = Path(directory or os.environ.get("DUB_CLOUD_LOCK_DIR") or settings_db().parent / "cloud-slots")
        self.directory.mkdir(parents=True, exist_ok=True)
        self.local = threading.Semaphore(count)

    @staticmethod
    def _try_lock(handle):
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False

    @staticmethod
    def _unlock(handle):
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass

    def busy(self):
        """Slots held right now by any process on this machine (a held slot refuses a second lock)."""
        count = 0
        for slot in range(self.count):
            path = self.directory / f"slot-{slot}.lock"
            if not path.exists():
                continue
            try:
                with open(path, "a+b") as handle:
                    handle.seek(0)
                    if self._try_lock(handle):
                        self._unlock(handle)
                    else:
                        count += 1
            except OSError:
                count += 1
        return count

    @contextmanager
    def hold(self):
        with self.local:
            while True:
                for slot in range(self.count):
                    handle = open(self.directory / f"slot-{slot}.lock", "a+b")
                    handle.seek(0)
                    if self._try_lock(handle):
                        try:
                            yield slot
                        finally:
                            self._unlock(handle)
                            handle.close()
                        return
                    handle.close()
                time.sleep(0.2 + random.random() * 0.3)


class Client:
    def __init__(self, config=None, opener=None):
        self.config = require_config(config)
        # HTTPS_PROXY/NO_PROXY apply where a machine only reaches the internet through a proxy (cloud runners);
        # the Windows system proxy settings are not read.
        self.opener = opener or build_opener(ProxyHandler(getproxies_environment()))
        self.keys = [self.config["api_key"], *self.config.get("extra_api_keys", [])]
        # Slots 0..n-1 belong to the first key, n..2n-1 to the second and so on: a key never has more than n
        # requests in flight, wherever they come from (lock files are shared by every process on the machine).
        self.slots = SlotLock(self.config["max_concurrent"] * len(self.keys))
        self.lock = threading.Lock()
        self.usage = {"requests": 0, "input_tokens": 0, "output_tokens": 0, "cached_tokens": 0, "seconds": 0.0,
                      "retries": 0}
        self.reasoning_param = True  # send reasoning_effort / thinking (dropped if the server rejects it)
        self.reasoning = reasoning_effort()
        self.detect_lock = threading.Lock()

    def _scrub(self, text):
        for key in self.keys:
            if key:
                text = text.replace(key, "***")
        return text

    @property
    def model(self):
        return self.config["model"]

    @property
    def max_concurrent(self):
        """Requests that can be in flight at once over all keys (callers size their thread pools with it)."""
        return self.config["max_concurrent"] * len(self.keys)

    def _mask(self, key):
        return "..." + key[-4:] if key and len(key) > 8 else "***"

    def _record(self, tag=None, **event):
        """Best effort: a logging problem must never fail a translation. `tag` never overrides a logged field."""
        try:
            event = {**(tag or {}), **event}
            event = {"t": datetime.now(LOCAL_TZ).isoformat(timespec="milliseconds"), "pid": os.getpid(), **event}
            if os.environ.get("DUB_CLOUD_LOG_LABEL"):  # QA runs name themselves so a report can tell them apart
                event["run"] = os.environ["DUB_CLOUD_LOG_LABEL"]
            folder = os.environ.get("DUB_JOB_METRICS")
            if folder:
                fields = ("t", "kind", "model", "ok", "attempt", "ms", "input_tokens", "output_tokens",
                          "cached_tokens", "cache_write_tokens", "usage_reported")
                sample = {k: event[k] for k in fields if k in event}
                sample.update(stage=os.environ.get("DUB_JOB_STAGE"), format=self.config["format"])
                try:
                    with self.lock, (Path(folder) / "cloud-usage.jsonl").open("a", encoding="utf8") as handle:
                        handle.write(json.dumps(sample) + "\n")
                except OSError:
                    pass
            with open(request_log_path(), "a", encoding="utf-8") as handle:
                handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        except Exception:  # noqa: BLE001
            pass

    def _where(self, slot, flight):
        """Which key and slot carried a request and how many requests this process had in flight."""
        index = None if slot is None else min(slot // self.config["max_concurrent"], len(self.keys) - 1)
        return {"slot": slot, "key_index": index, "key": None if index is None else self._mask(self.keys[index]),
                "in_flight_proc": flight}

    def _key_for_slot(self, slot):
        return self.keys[min(slot // self.config["max_concurrent"], len(self.keys) - 1)]

    def _headers(self, key=None):
        key = key or self.config["api_key"]
        if self.config["format"] == "anthropic":
            return {"Content-Type": "application/json", "x-api-key": key,
                    "anthropic-version": ANTHROPIC_VERSION, "User-Agent": "pha-ngu/1.0"}
        return {"Content-Type": "application/json", "Authorization": "Bearer " + key,
                "User-Agent": "pha-ngu/1.0"}

    def _body(self, system, user, max_tokens, temperature, json_mode, reasoning="none"):
        budget = THINKING_BUDGET.get(reasoning, 0)
        if self.config["format"] == "anthropic":
            body = {"model": self.model, "max_tokens": max_tokens + budget, "temperature": temperature,
                    "system": system, "messages": [{"role": "user", "content": user}]}
            if budget and self.reasoning_param:  # extended thinking: its own budget and the default temperature
                body["thinking"] = {"type": "enabled", "budget_tokens": budget}
                del body["temperature"]
            return body
        body = {"model": self.model, "max_tokens": max_tokens + budget, "temperature": temperature,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.reasoning_param:
            body["reasoning_effort"] = reasoning
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        return body

    def _parse(self, result):
        """(text, truncated, usage) from either API's response."""
        if self.config["format"] == "anthropic":
            text = "".join(block.get("text", "") for block in result.get("content") or []
                           if block.get("type") == "text")
            usage = result.get("usage") or {}
            return text, result.get("stop_reason") == "max_tokens", {
                "input": usage.get("input_tokens", 0) or 0, "output": usage.get("output_tokens", 0) or 0,
                "cached": usage.get("cache_read_input_tokens", 0) or 0, "reasoning": None,
                "finish": result.get("stop_reason"), "id": result.get("id")}
        choice = result["choices"][0]
        usage = result.get("usage") or {}
        return (choice.get("message") or {}).get("content") or "", choice.get("finish_reason") == "length", {
            "input": usage.get("prompt_tokens", 0) or 0, "output": usage.get("completion_tokens", 0) or 0,
            "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0) or 0,
            "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "finish": choice.get("finish_reason"), "id": result.get("id")}

    @property
    def format(self):
        return self.config["format"]

    def detect_format(self):
        """Settle an "auto" format by one tiny request in each format: OpenAI Chat Completions, then
        Anthropic Messages. Returns the format that answered."""
        with self.detect_lock:
            if self.config["format"] in FORMATS:
                return self.config["format"]
            errors = []
            for candidate in FORMATS:
                self.config["format"] = candidate
                try:
                    text, _ = self.chat(PROBE_SYSTEM, PROBE_USER, max_tokens=16, temperature=0,
                                        timeout=PROBE_TIMEOUT, attempts=2, reasoning="none")
                    if text.strip():
                        return candidate
                    errors.append(f"{candidate}: trả lời rỗng")
                except CloudError as exc:
                    errors.append(f"{candidate}: {exc}")
            self.config["format"] = "auto"
            raise CloudError("API không trả lời theo định dạng OpenAI hay Anthropic. " + " | ".join(errors))

    def chat(self, system, user, max_tokens=4096, temperature=0.2, json_mode=False, timeout=240, attempts=ATTEMPTS,
             reasoning=None, tag=None):
        """Send one system+user request; returns (text, truncated). Retries transient failures.

        `reasoning` defaults to the configured effort; `max_tokens` is the answer's own budget, thinking is added.
        `tag` (a dict: what the request is for, how many lines it carries) goes into the request log, never to the API."""
        reasoning = self.reasoning if reasoning is None else reasoning
        if reasoning != "none":
            timeout = max(timeout, 600)  # thinking over a whole batch takes minutes when the API is busy
        if self.config["format"] not in FORMATS:
            self.detect_format()
        path = "/v1/messages" if self.config["format"] == "anthropic" else "/v1/chat/completions"
        url = endpoint(self.config["base_url"], path)
        last = None
        for attempt in range(attempts):
            body = self._body(system, user, max_tokens, temperature, json_mode, reasoning)
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            slot = flight = busy = None
            began = datetime.now(LOCAL_TZ)
            first_byte = None
            started = time.monotonic()
            try:
                with self.slots.hold() as slot:
                    key = self._key_for_slot(slot)
                    request = Request(url, data=data, headers=self._headers(key), method="POST")
                    started = time.monotonic()
                    with _inflight_lock:
                        _inflight["count"] += 1
                        flight = _inflight["count"]
                    busy = self.slots.busy()
                    try:
                        with self.opener.open(request, timeout=timeout) as response:
                            first_byte = round((time.monotonic() - started) * 1000)
                            response_headers = kept_headers(response.headers)
                            result = json.load(response)
                    finally:
                        with _inflight_lock:
                            _inflight["count"] -= 1
                text, truncated, usage = self._parse(result)
            except HTTPError as exc:
                detail = self._scrub(exc.read()[:400].decode("utf-8", "replace"))
                last = f"HTTP {exc.code}: {detail}"
                self._record(status=exc.code, ok=False, attempt=attempt + 1, retries=attempt,
                             **self._where(slot, flight), t_start=began.isoformat(timespec="milliseconds"),
                             ms=round((time.monotonic() - started) * 1000), request_bytes=len(data),
                             reasoning=reasoning, max_tokens=body.get("max_tokens"), model=self.model,
                             body=detail[:1000], headers=kept_headers(exc.headers),
                             busy_slots=busy if busy is not None else self.slots.busy(), tag=tag)
                if (exc.code == 400 and self.reasoning_param
                        and ("reasoning" in detail.lower() or "thinking" in detail.lower())):
                    self.reasoning_param = False  # a server that rejects the field: send without it
                    continue
                if exc.code == 400 and json_mode and "response_format" in detail:
                    json_mode = False
                    continue
                if exc.code in (401, 403):
                    raise CloudError(f"API từ chối khóa truy cập ({exc.code}). Kiểm tra API key trong File → Cài đặt.") from exc
                if exc.code == 404:
                    raise CloudError(f"Không tìm thấy endpoint hoặc model ({url}, {self.model}): {detail}") from exc
                # The proxy answers 400 for an upstream hiccup too (`openai_error`): try such a request again.
                # A bare `Bad Request` (no field named, no reason) is what the proxy sends for a request that
                # succeeds on the next try: about one in five on a busy day. A real bad request names its cause.
                if exc.code not in RETRY_STATUS and not (
                        exc.code == 400 and (("openai_error" in detail and attempt < 2)
                                             or (_bare_bad_request(detail) and attempt < attempts - 1))):
                    raise CloudError(f"Yêu cầu dịch cloud bị từ chối: {last}") from exc
            except (URLError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
                last = self._scrub(f"{type(exc).__name__}: {exc}")
                self._record(status="error", ok=False, attempt=attempt + 1, retries=attempt,
                             **self._where(slot, flight), t_start=began.isoformat(timespec="milliseconds"),
                             ms=round((time.monotonic() - started) * 1000), ttfb_ms=first_byte,
                             request_bytes=len(data), reasoning=reasoning, max_tokens=body.get("max_tokens"),
                             model=self.model, body=last[:1000], busy_slots=busy, tag=tag)
            else:
                elapsed = time.monotonic() - started
                self._record(status=200, ok=True, attempt=attempt + 1, retries=attempt, **self._where(slot, flight),
                             t_start=began.isoformat(timespec="milliseconds"), ms=round(elapsed * 1000),
                             ttfb_ms=first_byte, request_bytes=len(data), reasoning=reasoning,
                             max_tokens=body.get("max_tokens"), model=self.model, input_tokens=usage["input"],
                             cached_tokens=usage["cached"], output_tokens=usage["output"],
                             usage_reported=all((result.get("usage") or {}).get(k) is not None for k in
                                                (("input_tokens", "output_tokens") if self.format == "anthropic"
                                                 else ("prompt_tokens", "completion_tokens"))),
                             cache_write_tokens=(result.get("usage") or {}).get("cache_creation_input_tokens", 0),
                             reasoning_tokens=usage["reasoning"], finish_reason=usage["finish"],
                             truncated=truncated, answer_chars=len(text or ""), response_id=usage["id"],
                             tokens_per_s=round(usage["output"] / elapsed, 1) if elapsed > 0 else None,
                             headers=response_headers, busy_slots=busy, tag=tag)
                with self.lock:
                    self.usage["requests"] += 1
                    self.usage["input_tokens"] += usage["input"]
                    self.usage["output_tokens"] += usage["output"]
                    self.usage["cached_tokens"] += usage["cached"]
                    self.usage["seconds"] += time.monotonic() - started
                    trace = os.environ.get("DUB_CLOUD_TRACE")
                    if trace:  # QA only: every prompt and answer, for finding where a bad line came from
                        with open(trace, "a", encoding="utf-8") as handle:
                            handle.write(json.dumps({"tag": tag, "response_id": usage["id"],
                                                     "system": system, "user": _trace_content(user), "answer": text,
                                                     "temperature": temperature,
                                                     "reasoning": reasoning, "output_tokens": usage["output"],
                                                     "input_tokens": usage["input"], "cached_tokens": usage["cached"],
                                                     "seconds": round(time.monotonic() - started, 1)},
                                                    ensure_ascii=False) + "\n")
                return text, truncated
            with self.lock:
                self.usage["retries"] += 1
            if attempt + 1 < attempts:
                time.sleep(min(30, 2 ** attempt) + random.random())
        raise CloudError(f"Dịch cloud thất bại sau {attempts} lần thử: {last}")

    def list_models(self, timeout=30):
        request = Request(endpoint(self.config["base_url"], "/v1/models"), headers=self._headers(), method="GET")
        try:
            with self.slots.hold(), self.opener.open(request, timeout=timeout) as response:
                result = json.load(response)
        except HTTPError as exc:
            detail = self._scrub(exc.read()[:300].decode("utf-8", "replace"))
            raise CloudError(f"Không lấy được danh sách model (HTTP {exc.code}): {detail}") from exc
        except (URLError, OSError, ValueError) as exc:
            raise CloudError(f"Không kết nối được tới {self.config['base_url']}: {exc}") from exc
        return sorted(str(item.get("id")) for item in result.get("data") or [] if isinstance(item, dict) and item.get("id"))


PROBE_SYSTEM = "Reply with one Vietnamese word only."
PROBE_USER = "你好"
# A check runs before a job starts and while the settings dialog waits: a hanging API must fail fast.
PROBE_TIMEOUT = 30


def check(output):
    """Worker `cloud-check`: detect the API format, send one tiny request and list the models.

    Writes {ok, format, models, message}; the app saves the settings only when ok is true."""
    from common import write_json
    report = {"ok": False, "format": "", "models": [], "message": ""}
    try:
        client = Client()
        started = time.monotonic()
        if client.format in FORMATS:
            text, _ = client.chat(PROBE_SYSTEM, PROBE_USER, max_tokens=16, temperature=0,
                                  timeout=PROBE_TIMEOUT, attempts=2, reasoning="none")
            report["ok"] = bool(text.strip())
        else:
            client.detect_format()  # its probe already proved a non-empty answer
            report["ok"] = True
        report["format"] = client.format
        label = "OpenAI-compatible" if report["format"] == "openai" else "Anthropic Messages"
        report["message"] = (f"Kết nối được {client.model} qua {label} ({time.monotonic() - started:.1f} giây)."
                             if report["ok"] else "Model trả lời rỗng.")
        try:
            report["models"] = client.list_models(timeout=PROBE_TIMEOUT)
        except CloudError:
            pass  # some proxies do not list models; the request above already proved the settings
    except CloudError as exc:
        report["message"] = str(exc)
    write_json(output, report)
