"""A minimal JSON API over R1 and value checking, on Python's standard library only.

    ph-address serve --host 127.0.0.1 --port 8000

- `GET /health`: `{"status": "ok", "version": ...}`.
- `POST /resolve` with `{"addresses": ["...", ...]}` (or `{"address": "..."}`): one result per
  address, with the town, barangay and province R1 settles (or nulls), the evidence, and a town
  withheld for review, if any.
- `POST /check` with `{"rows": [{"address": "...", "typed_town": "..."}, ...]}`: one verdict per
  row (keep, respell, fill, correct, flag), its basis, the town to write, and its triage group.
  Readiness comes from the reference audit (`src/ph_address/data/verdict_audit.json`).

Limits: a body of at most 1 MB with a declared Content-Length, at most 1,000 addresses or rows
a request, each address a string of at most 1,000 characters and 50 comma-separated parts, and
30 seconds to send a request. Nothing is logged, not even errors (which return a plain 500), and
addresses are never written anywhere. Meant to run behind a proxy or on localhost; it has no
authentication of its own.
"""

from __future__ import annotations

import json
import re
import sys
import threading
import time
import uuid
from collections import Counter
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ph_address import __version__
from ph_address.resolve import Resolver
from ph_address.triage import AUDIT_FILE, load_cleared
from ph_address.verdicts import NOT_CONTRADICTED, TownChecker

MAX_BODY = 1_000_000
MAX_ITEMS = 1_000
MAX_CHARACTERS = 1_000  # as `io.MAX_ADDRESS_LENGTH`: no address is longer
MAX_PARTS = 50  # bounds the work per address: R1's time grows with the number of parts
TIMEOUT_SECONDS = 30


class Service:
    """Loads R1, the checker and the reference audit once, and answers requests."""

    def __init__(self, audit_file: Path = AUDIT_FILE) -> None:
        self.resolver = Resolver()
        self.checker = TownChecker(self.resolver)
        self.cleared = load_cleared(audit_file)
        self.gaz = self.resolver.gaz

    def _town(self, code: str | None) -> dict[str, Any] | None:
        if not code:
            return None
        town = self.gaz.towns[code]
        return {"code": code, "name": town.name, "province": town.province}

    def resolve(self, address: object) -> dict[str, Any]:
        found = self.resolver.resolve(address)
        barangay = self.gaz.barangays[found.barangay_code] if found.barangay_code else None
        return {
            "town": self._town(found.town_code),
            "barangay": {"code": barangay.code, "name": barangay.name} if barangay else None,
            "province": found.province,
            "evidence": found.evidence,
            "review_town": self._town(found.review_town_code),
        }

    def check(self, address: object, typed: object) -> dict[str, Any]:
        verdict = self.checker.check(address, typed)
        if not (isinstance(address, str) and address.strip()) and not (
            isinstance(typed, str) and typed.strip()
        ):
            group = "missing"
        elif verdict.basis == NOT_CONTRADICTED:
            group = "not verified"
        elif verdict.verdict == "flag" or (verdict.verdict, verdict.basis) not in self.cleared:
            group = "needs checking"
        else:
            group = "ready"
        return {
            "verdict": verdict.verdict,
            "basis": verdict.basis,
            "town": self._town(verdict.town_code),
            "group": group,
        }


def _items(body: dict[str, Any], many: str, one: str) -> list[Any]:
    items = body.get(many, [body[one]] if one in body else None)
    if not isinstance(items, list):
        raise ValueError(f"send {many!r} as a list (or one {one!r})")
    if len(items) > MAX_ITEMS:
        raise ValueError(f"at most {MAX_ITEMS:,} items a request")
    return items


def _address(value: object) -> object:
    """An address as sent: a string within the limits, or null (read as blank)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("each address is a string (or null)")
    if len(value) > MAX_CHARACTERS or value.count(",") >= MAX_PARTS:
        raise ValueError(
            f"an address has at most {MAX_CHARACTERS:,} characters and {MAX_PARTS} parts"
        )
    return value


class Metrics:
    """Counts for monitoring, never addresses: requests by path and status, addresses resolved
    by evidence kind (how much is filled and how), and time spent. Served at GET /metrics in the
    Prometheus text format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: Counter[tuple[str, int]] = Counter()
        self.evidence: Counter[str] = Counter()
        self.seconds = 0.0

    def record(self, path: str, status: int, seconds: float, evidence: list[str]) -> None:
        with self._lock:
            self.requests[(path, status)] += 1
            self.evidence.update(evidence)
            self.seconds += seconds

    def text(self) -> str:
        with self._lock:
            lines = ["# TYPE ph_address_requests_total counter"]
            lines += [
                f'ph_address_requests_total{{path="{path}",status="{status}"}} {count}'
                for (path, status), count in sorted(self.requests.items())
            ]
            lines.append("# TYPE ph_address_addresses_total counter")
            lines += [
                f'ph_address_addresses_total{{evidence="{kind}"}} {count}'
                for kind, count in sorted(self.evidence.items())
            ]
            lines.append("# TYPE ph_address_request_seconds_total counter")
            lines.append(f"ph_address_request_seconds_total {self.seconds:.6f}")
        return "\n".join(lines) + "\n"


_REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


def make_handler(service: Service, counts: Metrics | None = None) -> type[BaseHTTPRequestHandler]:
    metrics = counts or Metrics()

    class Handler(BaseHTTPRequestHandler):
        server_version = f"ph-address/{__version__}"
        timeout = TIMEOUT_SECONDS  # a client that stops sending doesn't hold a thread

        def _send(
            self,
            status: HTTPStatus,
            payload: object,
            evidence: list[str] | None = None,
            content_type: str = "application/json; charset=utf-8",
        ) -> None:
            data = (
                payload.encode("utf-8")
                if isinstance(payload, str)
                else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            )
            # the caller's request id is echoed (to join with its own logs), else a new one
            given = self.headers.get("X-Request-ID", "")
            request_id = given if _REQUEST_ID.fullmatch(given) else uuid.uuid4().hex
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Request-ID", request_id)
            self.end_headers()
            self.wfile.write(data)
            path = urlsplit(self.path).path
            known = path if path in ("/health", "/metrics", "/resolve", "/check") else "other"
            metrics.record(known, int(status), time.perf_counter() - self._started, evidence or [])

        def send_error(
            self, code: int, message: str | None = None, explain: str | None = None
        ) -> None:
            # errors raised by http.server itself (an unknown method, a bad request line) go
            # through _send too, so they carry a request id and are counted
            if not hasattr(self, "_started"):
                self._started = time.perf_counter()
            if not hasattr(self, "headers"):
                super().send_error(code, message, explain)
                return
            self.close_connection = True
            self._send(HTTPStatus(code), {"error": message or HTTPStatus(code).phrase})

        def handle_one_request(self) -> None:
            self._started = time.perf_counter()
            super().handle_one_request()

        def log_message(self, format: str, *args: Any) -> None:
            pass  # requests carry addresses; nothing is logged

        def log_error(self, format: str, *args: Any) -> None:
            pass

        def do_GET(self) -> None:
            if urlsplit(self.path).path == "/health":
                self._send(HTTPStatus.OK, {"status": "ok", "version": __version__})
            elif urlsplit(self.path).path == "/metrics":
                self._send(HTTPStatus.OK, metrics.text(), content_type="text/plain; version=0.0.4")
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            declared = self.headers.get("Content-Length")
            if declared is None or not declared.strip().isdigit():
                self._send(HTTPStatus.LENGTH_REQUIRED, {"error": "send a numeric Content-Length"})
                return
            length = int(declared)
            if length > MAX_BODY:
                self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "body over 1 MB"})
                return
            try:
                raw = self.rfile.read(length)
                if len(raw) < length:
                    raise ValueError("the body is shorter than its Content-Length")
                body = json.loads(raw.decode("utf-8") or "{}")
                if not isinstance(body, dict):
                    raise ValueError("send a JSON object")
                route = urlsplit(self.path).path  # the same path the counters use
                if route == "/resolve":
                    addresses = _items(body, "addresses", "address")
                    results = [service.resolve(_address(a)) for a in addresses]
                    self._send(
                        HTTPStatus.OK,
                        {"results": results},
                        evidence=[str(r.get("evidence", "none")) for r in results],
                    )
                elif route == "/check":
                    rows = _items(body, "rows", "row")
                    if not all(isinstance(row, dict) for row in rows):
                        raise ValueError("each row is an object with 'address' and 'typed_town'")
                    results = [
                        service.check(_address(row.get("address")), row.get("typed_town"))
                        for row in rows
                    ]
                    self._send(HTTPStatus.OK, {"results": results})
                else:
                    self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except UnicodeDecodeError:
                self._send(HTTPStatus.BAD_REQUEST, {"error": "send the body as UTF-8 JSON"})
            except (ValueError, KeyError) as error:
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            except Exception:
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "the request failed"})

    return Handler


class Server(ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = True
    # on Windows SO_REUSEADDR lets a second server share a port that is in use
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request: Any, client_address: Any) -> None:
        pass  # a dropped client isn't logged: the log would carry its address


def serve(host: str = "127.0.0.1", port: int = 8000, audit_file: Path = AUDIT_FILE) -> None:
    server = Server((host, port), make_handler(Service(audit_file)))
    print(f"ph-address {__version__} on http://{host}:{port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()
