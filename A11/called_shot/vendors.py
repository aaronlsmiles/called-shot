"""The four vendor adapters (plain HTTP, no SDKs) behind the interface the harness talks to.

Settings (model, prices, batch limits, per-arm reasoning and caps) come from protocol/settings.json, so they are
sealed with the protocol. Keys are read from the environment at call time and appear only in request headers.
`send` always uses the standard route; to price a standard-route run correctly, pass route="standard" to `make`.
"""
import base64
import json
import math
import os
import re
import struct
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

SETTINGS_PATH = Path(__file__).resolve().parent.parent / "protocol" / "settings.json"
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    model: str                  # the model name the API returned, logged with every answer
    truncated: bool = False     # the reply hit the token cap
    refused: bool = False       # the vendor declined (e.g. Anthropic stop_reason "refusal")
    raw: str = ""               # the whole response body, held back with the reply


class Vendor(Protocol):
    name: str

    def estimate_usd(self, item) -> float:
        """Cost of sending this item, worked out before the call."""
        ...

    def send(self, item) -> Reply:
        """One call, no tools, no fallback to another model."""
        ...

    def usd(self, reply: Reply) -> float:
        """Cost of a finished call from its token counts."""
        ...


class BatchVendor(Vendor, Protocol):
    max_batch_bytes: int        # largest submission the vendor's batch route accepts, with margin

    def request_bytes(self, item) -> int:
        """Size of this item's request as it would be submitted."""
        ...

    def submit(self, items) -> str:
        """Submit one batch; each request's custom id is the item's code. Returns the batch id."""
        ...

    def status(self, batch_id: str) -> str:
        """"running", "done" or "failed"."""
        ...

    def collect(self, batch_id: str) -> dict:
        """item code -> Reply, or None for a request the batch errored on."""
        ...


class VendorError(Exception):
    """A request the vendor rejected or a response that cannot be read; never carries a key."""


def _http(method: str, url: str, headers: dict, body=None, timeout: float = 600.0):
    """(status, body bytes, lower-cased response headers). `body` is bytes or an open file (the caller sets
    Content-Length for a file). HTTP errors are returned, not raised."""
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
    except urllib.error.HTTPError as e:
        return e.code, e.read(), {k.lower(): v for k, v in e.headers.items()}
    except urllib.error.URLError as e:
        raise VendorError(f"network error: {type(e.reason).__name__}") from None


def _compact(obj) -> str:
    return json.dumps(obj, separators=(",", ":"))


def _png_size(path: str) -> tuple[int, int]:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != _PNG_SIGNATURE:
        raise ValueError(f"{path} is not a PNG; the protocol sends PNG frames")
    return struct.unpack(">II", head[16:24])


def _b64(path: str) -> str:
    data = Path(path).read_bytes()
    if data[:8] != _PNG_SIGNATURE:
        raise ValueError(f"{path} is not a PNG; the protocol sends PNG frames")
    return base64.b64encode(data).decode()


def _text_tokens(s: str) -> int:
    return math.ceil(len(s) / 4)


def _error_text(body: bytes) -> str:
    text = body.decode("utf-8", "replace")
    try:
        d = json.loads(text)
        e = d.get("error", d)
        if isinstance(e, dict):
            text = f"{e.get('type') or e.get('status') or e.get('code') or ''} {e.get('message') or ''}".strip()
        elif e:
            text = str(e)
    except (ValueError, AttributeError):
        pass
    return text[:300]


def _jsonl_lines(body: bytes):
    for line in body.decode("utf-8").splitlines():
        if line.strip():
            yield line


def _spool_to_file(lines, prefix: bytes = b"", suffix: bytes = b""):
    """Write the lines (newline-joined) to a temp file between prefix and suffix; returns (path, size). A
    batch can be larger than is sensible to hold as one bytes object."""
    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "wb") as f:
        f.write(prefix)
        first = True
        for line in lines:
            if not first:
                f.write(b"\n")
            f.write(line.encode("utf-8"))
            first = False
        f.write(suffix)
    return path, os.path.getsize(path)


class _Adapter:
    name = ""
    key_env = ""
    batch_job_label = "called-shot-batch"

    def __init__(self, model: str, arm: dict, price: dict, max_batch_bytes: int, extra: dict | None = None,
                 pass_no: int = 1):
        self.model = model
        self.arm = dict(arm)
        self.route = arm["route"]
        self.cap = arm["cap"]
        self.price = price[self.route]
        self.max_batch_bytes = max_batch_bytes
        self.extra = extra or {}
        self.pass_no = pass_no
        # Set by the harness before each round, so a retry can carry its own seed where a vendor takes one.
        self.attempt = 1
        self._codes: dict[str, list[str]] = {}

    @property
    def settings(self) -> dict:
        """What the harness logs with every answer (plan §5.3): the model, the arm as sent, the pass and the price."""
        return {"vendor": self.name, "model": self.model, "arm": self.arm, "pass": self.pass_no,
                "attempt": self.attempt, "price_usd_per_mtok": self.price, "extra": self.extra}

    # request building -------------------------------------------------------------------------------------

    def _blocks(self, item):
        """The page text, then each image preceded by its label: ("text", s) and ("image", base64 png)."""
        blocks = [("text", item.text)]
        for i, path in enumerate(item.image_paths):
            if i < len(item.labels):
                blocks.append(("text", item.labels[i]))
            blocks.append(("image", _b64(path)))
        return blocks

    def build_body(self, item) -> dict:
        raise NotImplementedError

    def batch_line(self, item) -> dict:
        raise NotImplementedError

    def request_bytes(self, item) -> int:
        return len(_compact(self.batch_line(item)).encode("utf-8")) + 1

    # headers and routes -----------------------------------------------------------------------------------

    def _key(self) -> str:
        key = os.environ.get(self.key_env)
        if not key:
            raise VendorError(f"{self.key_env} is not set")
        return key

    def _auth(self) -> dict:
        raise NotImplementedError

    def _json(self, method: str, url: str, payload=None, timeout: float = 600.0):
        headers = {**self._auth(), "content-type": "application/json", "user-agent": "called-shot/0"}
        data = _compact(payload).encode("utf-8") if payload is not None else None
        status, body, _ = _http(method, url, headers, data, timeout)
        if status >= 300:
            raise VendorError(f"{self.name} HTTP {status}: {_error_text(body)}")
        return body

    def _raw_get(self, url: str, timeout: float = 600.0) -> bytes:
        status, body, _ = _http("GET", url, {**self._auth(), "user-agent": "called-shot/0"}, None, timeout)
        if status >= 300:
            raise VendorError(f"{self.name} HTTP {status}: {_error_text(body)}")
        return body

    def send(self, item) -> Reply:
        raw = self._json("POST", self._standard_url(), self.build_body(item))
        return self.parse(raw.decode("utf-8"))

    def _standard_url(self) -> str:
        raise NotImplementedError

    # parsing ----------------------------------------------------------------------------------------------

    def parse(self, raw: str) -> Reply:
        """A standard response body, or one batch result line, to a Reply holding `raw` whole."""
        return self._reply(self._unwrap(json.loads(raw)), raw)

    def _unwrap(self, d: dict) -> dict:
        return d

    def _reply(self, d: dict, raw: str) -> Reply:
        raise NotImplementedError

    # cost -------------------------------------------------------------------------------------------------

    def image_tokens(self, width: int, height: int) -> int:
        raise NotImplementedError

    def estimate_usd(self, item) -> float:
        tokens = _text_tokens(item.text) + sum(_text_tokens(t) for t in item.labels)
        tokens += sum(self.image_tokens(*_png_size(p)) for p in item.image_paths)
        return (tokens * self.price["in"] + self._output_ceiling() * self.price["out"]) / 1e6

    def _output_ceiling(self) -> int:
        return self.cap

    def usd(self, reply: Reply) -> float:
        return (reply.input_tokens * self.price["in"] + reply.output_tokens * self.price["out"]) / 1e6

    # batch route ------------------------------------------------------------------------------------------

    def _check_codes(self, items):
        codes = [it.code for it in items]
        if len(set(codes)) != len(codes):
            raise ValueError("duplicate item codes in one batch")
        return codes

    def submit(self, items) -> str:
        raise NotImplementedError

    def status(self, batch_id: str) -> str:
        raise NotImplementedError

    def collect(self, batch_id: str) -> dict:
        raise NotImplementedError

    def _results(self, batch_id: str, pairs) -> dict:
        """code -> Reply from (code, raw line) pairs; None for a line that errored or cannot be read, and for
        any submitted code with no line."""
        out = {code: None for code in self._codes.get(batch_id, [])}
        for code, raw in pairs:
            try:
                out[code] = self.parse(raw)
            except (VendorError, ValueError, KeyError, TypeError):
                out[code] = None
        return out


# Anthropic ----------------------------------------------------------------------------------------------------

class Anthropic(_Adapter):
    name = "anthropic"
    key_env = "ANTHROPIC_API_KEY"
    base = "https://api.anthropic.com"
    version = "2026-10-21"
    _custom_id = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")

    def _auth(self):
        return {"x-api-key": self._key(), "anthropic-version": self.version}

    def _standard_url(self):
        return f"{self.base}/v1/messages"

    def build_body(self, item):
        content = []
        for kind, value in self._blocks(item):
            if kind == "text":
                content.append({"type": "text", "text": value})
            else:
                content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": value}})
        return {"model": self.model, "max_tokens": self.cap, "output_config": {"effort": self.arm["effort"]},
                "messages": [{"role": "user", "content": content}]}

    def batch_line(self, item):
        if not self._custom_id.match(item.code):
            raise ValueError("an Anthropic custom_id must match ^[a-zA-Z0-9_-]{1,64}$")
        return {"custom_id": item.code, "params": self.build_body(item)}

    def image_tokens(self, w, h):
        return math.ceil(w / 28) * math.ceil(h / 28)

    def _unwrap(self, d):
        if "result" in d:
            r = d["result"]
            if r.get("type") != "succeeded":
                raise VendorError(f"batch request {r.get('type')}")
            return r["message"]
        if d.get("type") == "error":
            raise VendorError(_error_text(json.dumps(d).encode()))
        return d

    def _reply(self, d, raw):
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        usage = d.get("usage", {})
        stop = d.get("stop_reason")
        return Reply(text, usage.get("input_tokens", 0), usage.get("output_tokens", 0), d.get("model", ""),
                     truncated=stop == "max_tokens", refused=stop == "refusal", raw=raw)

    def submit(self, items):
        codes = self._check_codes(items)
        body = self._json("POST", f"{self.base}/v1/messages/batches",
                          {"requests": [self.batch_line(it) for it in items]})
        batch_id = json.loads(body)["id"]
        self._codes[batch_id] = codes
        return batch_id

    def status(self, batch_id):
        s = json.loads(self._json("GET", f"{self.base}/v1/messages/batches/{batch_id}"))["processing_status"]
        return {"in_progress": "running", "canceling": "running", "ended": "done"}.get(s, "failed")

    def collect(self, batch_id):
        body = self._raw_get(f"{self.base}/v1/messages/batches/{batch_id}/results")
        return self._results(batch_id, ((json.loads(line)["custom_id"], line) for line in _jsonl_lines(body)))


# OpenAI -------------------------------------------------------------------------------------------------------

class _ResponsesShape:
    """Response parsing shared by the OpenAI and xAI Responses routes."""

    def _responses_reply(self, d, raw):
        text, refused = [], False
        for o in d.get("output", []):
            if o.get("type") != "message":
                continue
            for part in o.get("content", []):
                if part.get("type") == "output_text":
                    text.append(part.get("text", ""))
                elif part.get("type") == "refusal":
                    refused = True
        usage = d.get("usage", {})
        reason = (d.get("incomplete_details") or {}).get("reason")
        refused = refused or reason == "content_filter"
        truncated = d.get("status") == "incomplete" and reason != "content_filter"
        return Reply("".join(text), usage.get("input_tokens", 0), self._billed_output(usage), d.get("model", ""),
                     truncated=truncated, refused=refused, raw=raw)

    def _billed_output(self, usage):
        return usage.get("output_tokens", 0)

    def _check_status(self, d):
        if d.get("status") == "failed" or (d.get("error") and "output" not in d):
            raise VendorError(_error_text(json.dumps({"error": d.get("error")}).encode()))


class OpenAI(_ResponsesShape, _Adapter):
    name = "openai"
    key_env = "OPENAI_API_KEY"
    base = "https://api.openai.com"

    def _auth(self):
        return {"authorization": f"Bearer {self._key()}"}

    def _standard_url(self):
        return f"{self.base}/v1/responses"

    def build_body(self, item):
        content = []
        for kind, value in self._blocks(item):
            if kind == "text":
                content.append({"type": "input_text", "text": value})
            else:
                content.append({"type": "input_image", "image_url": f"data:image/png;base64,{value}",
                                "detail": self.arm["detail"]})
        return {"model": self.model, "input": [{"role": "user", "content": content}],
                "reasoning": {"effort": self.arm["effort"]}, "max_output_tokens": self.cap, "store": False}

    def batch_line(self, item):
        return {"custom_id": item.code, "method": "POST", "url": "/v1/responses", "body": self.build_body(item)}

    def image_tokens(self, w, h):
        return math.ceil(math.ceil(w / 32) * math.ceil(h / 32) * 1.2)

    def _unwrap(self, d):
        if "custom_id" in d and "response" in d:
            resp = d.get("response")
            if d.get("error") or not resp or resp.get("status_code") != 200:
                raise VendorError("batch request failed")
            d = resp["body"]
        self._check_status(d)
        return d

    def _reply(self, d, raw):
        return self._responses_reply(d, raw)

    def _upload(self, lines) -> str:
        boundary = "cs" + os.urandom(8).hex()
        prefix = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\nbatch\r\n"
                  f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"batch.jsonl\"\r\n"
                  f"Content-Type: application/jsonl\r\n\r\n").encode()
        suffix = f"\r\n--{boundary}--\r\n".encode()
        path, size = _spool_to_file(lines, prefix, suffix)
        try:
            headers = {**self._auth(), "content-type": f"multipart/form-data; boundary={boundary}",
                       "content-length": str(size), "user-agent": "called-shot/0"}
            with open(path, "rb") as f:
                status, body, _ = _http("POST", f"{self.base}/v1/files", headers, f)
        finally:
            os.unlink(path)
        if status >= 300:
            raise VendorError(f"openai HTTP {status}: {_error_text(body)}")
        return json.loads(body)["id"]

    def submit(self, items):
        codes = self._check_codes(items)
        file_id = self._upload(_compact(self.batch_line(it)) for it in items)
        body = self._json("POST", f"{self.base}/v1/batches", {"input_file_id": file_id, "endpoint": "/v1/responses",
                                                              "completion_window": "24h"})
        batch_id = json.loads(body)["id"]
        self._codes[batch_id] = codes
        return batch_id

    def _batch(self, batch_id):
        return json.loads(self._json("GET", f"{self.base}/v1/batches/{batch_id}"))

    def status(self, batch_id):
        b = self._batch(batch_id)
        s = b["status"]
        if s == "completed" or (s == "expired" and b.get("output_file_id")):
            return "done"
        if s in ("validating", "in_progress", "finalizing", "cancelling"):
            return "running"
        return "failed"

    def collect(self, batch_id):
        b = self._batch(batch_id)
        pairs = []
        if b.get("output_file_id"):
            body = self._raw_get(f"{self.base}/v1/files/{b['output_file_id']}/content")
            pairs = [(json.loads(line)["custom_id"], line) for line in _jsonl_lines(body)]
        return self._results(batch_id, pairs)


# Google -------------------------------------------------------------------------------------------------------

class Google(_Adapter):
    name = "google"
    key_env = "GOOGLE_API_KEY"
    base = "https://generativelanguage.googleapis.com"
    _resolution_tokens = {"low": 280, "medium": 560, "high": 1120}
    _blocked = {"SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "IMAGE_SAFETY"}

    def _auth(self):
        return {"x-goog-api-key": self._key()}

    def _standard_url(self):
        return f"{self.base}/v1beta/models/{self.model}:generateContent"

    def build_body(self, item):
        parts = []
        for kind, value in self._blocks(item):
            if kind == "text":
                parts.append({"text": value})
            else:
                parts.append({"inlineData": {"mimeType": "image/png", "data": value}})
        config = {"maxOutputTokens": self.cap, "thinkingConfig": {"thinkingLevel": self.arm["thinking_level"]},
                  "mediaResolution": f"MEDIA_RESOLUTION_{self.arm['media_resolution'].upper()}"}
        by_attempt = self.arm.get("seed_by_pass_and_attempt")
        seeds = self.arm.get("seed_by_pass")
        if by_attempt:
            # A fixed seed reproduces a reply token for token (smoke test), so a retry with the pass's own seed
            # would mostly repeat the reply it replaces.
            config["seed"] = by_attempt[str(self.pass_no)][str(self.attempt)]
        elif seeds:
            config["seed"] = seeds[str(self.pass_no)]
        return {"contents": [{"role": "user", "parts": parts}], "generationConfig": config}

    def batch_line(self, item):
        return {"key": item.code, "request": self.build_body(item)}

    def image_tokens(self, w, h):
        return self._resolution_tokens[self.arm["media_resolution"]]

    def _unwrap(self, d):
        if "key" in d:
            if d.get("error") or "response" not in d:
                raise VendorError("batch request failed")
            return d["response"]
        if "error" in d and "candidates" not in d and "promptFeedback" not in d:
            raise VendorError(_error_text(json.dumps(d).encode()))
        return d

    def _reply(self, d, raw):
        cand = (d.get("candidates") or [{}])[0]
        parts = (cand.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        usage = d.get("usageMetadata", {})
        finish = cand.get("finishReason")
        blocked = bool((d.get("promptFeedback") or {}).get("blockReason")) or finish in self._blocked
        return Reply(text, usage.get("promptTokenCount", 0),
                     usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
                     d.get("modelVersion", ""), truncated=finish == "MAX_TOKENS", refused=blocked, raw=raw)

    def _start_upload(self, size: int) -> str:
        headers = {**self._auth(), "x-goog-upload-protocol": "resumable", "x-goog-upload-command": "start",
                   "x-goog-upload-header-content-length": str(size), "x-goog-upload-header-content-type": "application/jsonl",
                   "content-type": "application/json", "user-agent": "called-shot/0"}
        status, body, resp = _http("POST", f"{self.base}/upload/v1beta/files", headers,
                                   _compact({"file": {"display_name": "called-shot-batch"}}).encode())
        if status >= 300 or "x-goog-upload-url" not in resp:
            raise VendorError(f"google HTTP {status}: {_error_text(body)}")
        return resp["x-goog-upload-url"]

    def _upload(self, lines) -> str:
        path, size = _spool_to_file(lines)
        try:
            upload_url = self._start_upload(size)
            headers = {"content-length": str(size), "x-goog-upload-offset": "0",
                       "x-goog-upload-command": "upload, finalize", "user-agent": "called-shot/0"}
            with open(path, "rb") as f:
                status, body, _ = _http("POST", upload_url, headers, f)
        finally:
            os.unlink(path)
        if status >= 300:
            raise VendorError(f"google HTTP {status}: {_error_text(body)}")
        return json.loads(body)["file"]["name"]

    def submit(self, items):
        codes = self._check_codes(items)
        file_name = self._upload(_compact(self.batch_line(it)) for it in items)
        body = self._json("POST", f"{self.base}/v1beta/models/{self.model}:batchGenerateContent",
                          {"batch": {"display_name": "called-shot-batch", "input_config": {"file_name": file_name}}})
        batch_id = json.loads(body)["name"]
        self._codes[batch_id] = codes
        return batch_id

    def _batch(self, batch_id):
        return json.loads(self._json("GET", f"{self.base}/v1beta/{batch_id}"))

    @staticmethod
    def _state(b):
        return (b.get("metadata") or {}).get("state") or b.get("state") or ""

    def status(self, batch_id):
        s = self._state(self._batch(batch_id))
        if s.endswith("SUCCEEDED"):
            return "done"
        if s.endswith(("FAILED", "CANCELLED", "EXPIRED")):
            return "failed"
        return "running"

    @staticmethod
    def _results_file(b):
        for holder in (b.get("response") or {}, (b.get("metadata") or {}).get("output") or {}, b.get("dest") or {},
                       (b.get("metadata") or {}).get("dest") or {}):
            name = holder.get("responsesFile") or holder.get("fileName")
            if name:
                return name
        raise VendorError("google batch has no results file")

    def collect(self, batch_id):
        name = self._results_file(self._batch(batch_id))
        body = self._raw_get(f"{self.base}/download/v1beta/{name}:download?alt=media")
        return self._results(batch_id, ((json.loads(line)["key"], line) for line in _jsonl_lines(body)))


# xAI ----------------------------------------------------------------------------------------------------------

class XAI(_ResponsesShape, _Adapter):
    name = "xai"
    key_env = "XAI_API_KEY"
    base = "https://api.x.ai"

    def _auth(self):
        return {"authorization": f"Bearer {self._key()}"}

    def _standard_url(self):
        return f"{self.base}/v1/responses"

    def build_body(self, item):
        content = []
        for kind, value in self._blocks(item):
            if kind == "text":
                content.append({"type": "input_text", "text": value})
            else:
                content.append({"type": "input_image", "image_url": f"data:image/png;base64,{value}"})
        return {"model": self.model, "input": [{"role": "user", "content": content}],
                "reasoning": {"effort": self.arm["effort"]}, "max_output_tokens": self.cap, "store": False}

    def batch_line(self, item):
        return {"batch_request_id": item.code, "batch_request": {"responses": self.build_body(item)}}

    def image_tokens(self, w, h):
        return math.ceil(w / 28) * math.ceil(h / 28)

    def _output_ceiling(self):
        return self.cap + self.arm.get("uncapped_reasoning_allowance_tokens", 0)

    def _billed_output(self, usage):
        # Whether output_tokens includes reasoning is undocumented; the larger of the two readings never undercounts.
        return max(usage.get("output_tokens", 0), usage.get("total_tokens", 0) - usage.get("input_tokens", 0))

    def _unwrap(self, d):
        if "batch_result" in d or "batch_request_id" in d:
            resp = (d.get("batch_result") or {}).get("response")
            if not resp:
                raise VendorError(d.get("error_message") or "batch request failed")
            for key in ("responses", "response", "chat_get_completion"):
                if isinstance(resp.get(key), dict):
                    resp = resp[key]
                    break
            d = resp
        self._check_status(d)
        return d

    def _reply(self, d, raw):
        if "choices" in d:
            choice = d["choices"][0]
            usage = d.get("usage", {})
            text = (choice.get("message") or {}).get("content") or ""
            out = usage.get("completion_tokens", 0) + (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
            return Reply(text, usage.get("prompt_tokens", 0), out, d.get("model", ""),
                         truncated=choice.get("finish_reason") == "length",
                         refused=choice.get("finish_reason") == "content_filter", raw=raw)
        return self._responses_reply(d, raw)

    def submit(self, items):
        codes = self._check_codes(items)
        created = json.loads(self._json("POST", f"{self.base}/v1/batches", {"name": "called-shot-batch"}))
        batch_id = created.get("batch_id") or created["id"]
        limit = self.extra.get("add_requests_max_bytes", 22_000_000)
        chunk, size = [], 0
        for it in items:
            line = self.batch_line(it)
            n = len(_compact(line).encode("utf-8"))
            if chunk and size + n > limit:
                self._json("POST", f"{self.base}/v1/batches/{batch_id}/requests", {"batch_requests": chunk})
                chunk, size = [], 0
            chunk.append(line)
            size += n
        if chunk:
            self._json("POST", f"{self.base}/v1/batches/{batch_id}/requests", {"batch_requests": chunk})
        self._codes[batch_id] = codes
        return batch_id

    def status(self, batch_id):
        state = json.loads(self._json("GET", f"{self.base}/v1/batches/{batch_id}")).get("state", {})
        if state.get("num_pending", 1) > 0:
            return "running"
        if state.get("num_requests", 0) > 0 and state.get("num_success", 0) == 0:
            return "failed"
        return "done"

    def collect(self, batch_id):
        pairs, token = [], None
        while True:
            url = f"{self.base}/v1/batches/{batch_id}/results?limit=100"
            if token:
                url += f"&pagination_token={token}"
            page = json.loads(self._raw_get(url))
            for r in page.get("results", []):
                pairs.append((r["batch_request_id"], _compact(r)))
            token = page.get("pagination_token")
            if not token:
                break
        return self._results(batch_id, pairs)


_ADAPTERS = {"anthropic": Anthropic, "openai": OpenAI, "google": Google, "xai": XAI}


def load_settings(path: Path | None = None) -> dict:
    return json.loads((path or SETTINGS_PATH).read_text())


def make(name: str, arm: dict, *, pass_no: int = 1, route: str | None = None, settings: dict | None = None):
    """The adapter for one vendor under one arm of protocol/settings.json (the arm dict itself is passed in).
    `route` overrides the arm's route, so a standard-route run is priced at the standard rate."""
    if name not in _ADAPTERS:
        raise ValueError(f"unknown vendor {name!r}")
    s = (settings or load_settings())[name]
    arm = {**arm, "route": route or arm["route"]}
    extra = {k: s[k] for k in ("add_requests_max_bytes",) if k in s}
    return _ADAPTERS[name](s["model"], arm, s["price_usd_per_mtok"], s["max_batch_bytes"], extra, pass_no)
