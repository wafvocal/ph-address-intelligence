"""A minimal JSON API over R1 and value checking, on Python's standard library only.

    ph-address serve --host 127.0.0.1 --port 8000

- `GET /health`: `{"status": "ok", "version": ...}`.
- `POST /resolve` with `{"addresses": ["...", ...]}` (or `{"address": "..."}`): one result per
  address, with the town, barangay and province R1 settles (or nulls), the evidence, and a town
  withheld for review, if any.
- `POST /check` with `{"rows": [{"address": "...", "typed_town": "..."}, ...]}`: one verdict per
  row (keep, respell, fill, correct, flag), its basis, the town to write, and its triage group.
  Readiness comes from the reference audit (`benchmarks/verdict_audit.json`).

Limits: a body of at most 1 MB and at most 1,000 addresses or rows a request. Nothing is
logged except the request line, and addresses are never written anywhere. Meant to run behind
a proxy or on localhost; it has no authentication of its own.
"""

from __future__ import annotations

import json
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from ph_address import __version__
from ph_address.resolve import Resolver
from ph_address.triage import AUDIT_FILE, load_cleared
from ph_address.verdicts import NOT_CONTRADICTED, TownChecker

MAX_BODY = 1_000_000
MAX_ITEMS = 1_000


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


def make_handler(service: Service) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = f"ph-address/{__version__}"

        def _send(self, status: HTTPStatus, payload: object) -> None:
            data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, format: str, *args: Any) -> None:
            pass  # requests carry addresses; nothing is logged

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(HTTPStatus.OK, {"status": "ok", "version": __version__})
            else:
                self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "body over 1 MB"})
                return
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError("send a JSON object")
                if self.path == "/resolve":
                    addresses = _items(body, "addresses", "address")
                    self._send(HTTPStatus.OK, {"results": [service.resolve(a) for a in addresses]})
                elif self.path == "/check":
                    rows = _items(body, "rows", "row")
                    if not all(isinstance(row, dict) for row in rows):
                        raise ValueError("each row is an object with 'address' and 'typed_town'")
                    results = [
                        service.check(row.get("address"), row.get("typed_town")) for row in rows
                    ]
                    self._send(HTTPStatus.OK, {"results": results})
                else:
                    self._send(HTTPStatus.NOT_FOUND, {"error": "not found"})
            except (ValueError, KeyError) as error:
                self._send(HTTPStatus.BAD_REQUEST, {"error": str(error)})

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8000, audit_file: Path = AUDIT_FILE) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(Service(audit_file)))
    print(f"ph-address {__version__} on http://{host}:{port}")
    try:
        server.serve_forever()
    finally:
        server.server_close()
