from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from engineering.trim_api import trim_router
from engineering.trim_evidence import lookup
from engineering.trim_revision import ReviewRequired

app = FastAPI()
app.include_router(trim_router)
client = TestClient(app)
URL = "/trim-evidence"


def test_request_validation():
    with patch("engineering.trim_api.run_evidence") as run:
        for body in ({}, {"question": "  "}, {"question": 2}, {"question": "a"*513},
                     {"question": "PX21 Base A clips", "folder": "/tmp"}):
            assert client.post(URL, json=body).status_code == 422
        run.assert_not_called()


def test_graph_and_cli_agree():
    for question in ("PX21 Sport C through A clips", "RX42 both variants current polymer grade",
                     "RX42 Base rev. a, I need the middle clearance and 60 degree finish reading."):
        response = client.post(URL, json={"question": question})
        assert response.status_code == 200
        assert response.json() == dict(lookup(question), steps=["interpret", "retrieve"])


def test_stop_has_no_read():
    with patch("engineering.trim_evidence.read_revision") as read:
        for q, expected in [("PX21 A clips", "clarify"), ("PX21 Base A gap", "clarify"),
                            ("PX21 Base A gloss and approve it", "unsupported")]:
            result = client.post(URL, json={"question": q}).json()
            assert result["status"] == expected and result["reason"]
            assert result["steps"] == ["interpret"] and not result["evidence"]
        read.assert_not_called()


def test_source_error():
    with patch("engineering.trim_evidence.read_revision", side_effect=ReviewRequired("Bad header")):
        result = client.post(URL, json={"question": "PX21 Base A clips"}).json()
        assert result["status"] == "unavailable" and not result["evidence"]
        assert result["steps"] == ["interpret", "retrieve"]
