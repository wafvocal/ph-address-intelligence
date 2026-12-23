"""The JSON API answers resolve and check requests, and refuses bad ones."""

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest

from ph_address.api import MAX_ITEMS, Server, Service, make_handler


@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    server = Server(("127.0.0.1", 0), make_handler(Service()))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def _post(url: str, payload: object) -> tuple[int, dict]:
    data = json.dumps(payload).encode()
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_health(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/health") as response:
        assert json.loads(response.read())["status"] == "ok"


def test_resolve(base_url: str) -> None:
    status, body = _post(
        f"{base_url}/resolve",
        {
            "addresses": [
                "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
                "PASIG",
                "PUROK 2, SAN ISIDRO",
            ]
        },
    )
    assert status == 200
    lipa, pasig, unsettled = body["results"]
    assert lipa["town"]["name"] == "City of Lipa"
    assert lipa["barangay"]["name"] == "San Carlos"
    assert pasig["town"] is None
    assert pasig["review_town"]["name"] == "City of Pasig"
    assert unsettled["town"] is None
    assert unsettled["evidence"] == "none"


def test_check(base_url: str) -> None:
    status, body = _post(
        f"{base_url}/check",
        {
            "rows": [
                {
                    "address": "123 RIZAL ST, BRGY SAN CARLOS, LIPA CITY, BATANGAS",
                    "typed_town": "Tanauan",
                },
                {"address": "", "typed_town": ""},
            ]
        },
    )
    assert status == 200
    corrected, missing = body["results"]
    assert (corrected["verdict"], corrected["group"]) == ("correct", "ready")
    assert corrected["town"]["name"] == "City of Lipa"
    assert missing["group"] == "missing"


@pytest.mark.parametrize(
    "payload",
    [
        [1, 2],
        {"addresses": "not a list"},
        {"addresses": ["x"] * (MAX_ITEMS + 1)},
        {"rows": ["not an object"]},
    ],
)
def test_bad_requests_are_refused(base_url: str, payload: object) -> None:
    path = "/check" if isinstance(payload, dict) and "rows" in payload else "/resolve"
    status, body = _post(f"{base_url}{path}", payload)
    assert status == 400
    assert "error" in body


def _raw(base_url: str, head: str, body: bytes = b"") -> bytes:
    """Send a hand-made request and return the raw reply (or b"" if the server closed)."""
    import socket
    from urllib.parse import urlsplit

    url = urlsplit(base_url)
    with socket.create_connection((url.hostname, url.port), timeout=40) as sock:
        sock.sendall(head.encode() + b"\r\n\r\n" + body)
        sock.shutdown(socket.SHUT_WR)
        chunks = []
        while chunk := sock.recv(65536):
            chunks.append(chunk)
    return b"".join(chunks)


@pytest.mark.parametrize("length", ["-1", "abc", None])
def test_a_bad_content_length_gets_an_answer(base_url: str, length: str | None) -> None:
    head = "POST /resolve HTTP/1.1\r\nHost: x\r\nContent-Type: application/json"
    if length is not None:
        head += f"\r\nContent-Length: {length}"
    reply = _raw(base_url, head, b'{"address": "PASIG"}')
    assert b" 411 " in reply.split(b"\r\n", 1)[0]


def test_deep_nesting_and_bad_bytes_get_a_clean_error(base_url: str) -> None:
    body = b"[" * 100_000
    reply = _raw(
        base_url, f"POST /resolve HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}", body
    )
    assert reply.split(b"\r\n", 1)[0].split()[1] in {b"400", b"500"}
    assert b"Traceback" not in reply
    status, _ = _post_bytes(base_url, b"\xff\xfe{")
    assert status == 400


def _post_bytes(base_url: str, data: bytes) -> tuple[int, dict]:
    request = urllib.request.Request(f"{base_url}/resolve", data=data)
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


@pytest.mark.parametrize("address", ["X" * 1_001, ", ".join(["A"] * 60), 42, ["BRGY 1"]])
def test_an_address_over_the_limits_or_not_text_is_refused(base_url: str, address: object) -> None:
    status, body = _post(f"{base_url}/resolve", {"addresses": [address]})
    assert status == 400
    assert "error" in body


def test_health_ignores_a_query_string(base_url: str) -> None:
    with urllib.request.urlopen(f"{base_url}/health?probe=1") as response:
        assert response.status == 200


def test_the_service_starts_from_any_folder(tmp_path, monkeypatch) -> None:
    """Found by the v1.0 audit: the reference audit was looked up relative to the repo root."""
    monkeypatch.chdir(tmp_path)
    assert Service().cleared


def test_every_response_carries_a_request_id(base_url: str) -> None:
    given = urllib.request.Request(f"{base_url}/health", headers={"X-Request-ID": "job-42"})
    with urllib.request.urlopen(given) as response:
        assert response.headers["X-Request-ID"] == "job-42"
    with urllib.request.urlopen(f"{base_url}/health") as response:
        assert len(response.headers["X-Request-ID"]) == 32  # a new one when none is sent


def test_metrics_count_requests_and_evidence_but_no_addresses(base_url: str) -> None:
    _post(f"{base_url}/resolve", {"address": "Brgy. Cristo Rey, Capas, Tarlac"})
    with urllib.request.urlopen(f"{base_url}/metrics") as response:
        text = response.read().decode()
    assert 'ph_address_requests_total{path="/resolve",status="200"}' in text
    assert 'ph_address_addresses_total{evidence="named"}' in text
    assert "Capas" not in text
    assert "Cristo" not in text


def test_an_unknown_method_gets_a_request_id_and_is_counted(base_url: str) -> None:
    request = urllib.request.Request(f"{base_url}/resolve", data=b"{}", method="PUT")
    with pytest.raises(urllib.error.HTTPError) as error:
        urllib.request.urlopen(request)
    assert error.value.code == 501
    assert error.value.headers["X-Request-ID"]


def test_a_query_string_doesnt_change_the_route(base_url: str) -> None:
    status, body = _post(f"{base_url}/resolve?source=test", {"address": "Capas, Tarlac"})
    assert status == 200
    assert body["results"][0]["town"]
