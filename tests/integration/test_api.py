"""The JSON API answers resolve and check requests, and refuses bad ones."""

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import ThreadingHTTPServer

import pytest

from ph_address.api import MAX_ITEMS, Service, make_handler


@pytest.fixture(scope="module")
def base_url() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Service()))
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
