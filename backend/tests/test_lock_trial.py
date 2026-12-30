"""Concurrent calls and request-local traces, without a loaded model."""
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from threading import Lock, Event
from time import sleep
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from engineering.api import create_app
from ingestion.local_specs import load_specs


class Store:
    def __init__(self):
        self.docs = [asdict(r) for r in load_specs()]
        self.encoder, self.index = Lock(), Lock()
        self.fail = False

    def embed(self, text):
        assert self.encoder.acquire(False)
        try:
            if self.fail:
                raise RuntimeError("sensitive")
            sleep(.002)
            return [1]
        finally:
            self.encoder.release()

    def find(self, vector, variant, period):
        assert self.index.acquire(False)
        try:
            sleep(.002)
            return [d.copy() for d in self.docs if d["variant"] == variant
                    and period in (d["status"], d["revision"])]
        finally:
            self.index.release()

    def close(self):
        pass


@pytest.mark.parametrize("split", [False, True])
def test_concurrent_isolation(split):
    store = Store()
    with TestClient(create_app(lambda: store, split_locks=split)) as client, \
            patch("engineering.api.logger.info") as log:
        def post(i):
            variant = "Sport" if i % 2 else "Base"
            r = client.post("/assist" if i % 3 else "/ask",
                            json={"question": f"What is the current FT17 {variant} gap?"})
            assert r.status_code == 200
            body = r.json()
            result = body.get("result", body)
            assert result["evidence"][0]["requirement_id"] == f"FT17-{variant.lower()}-B-01"
            assert body["trace_id"] == result["trace_id"] == r.headers["x-trace-id"]
            return result

        with ThreadPoolExecutor(6) as pool:
            results = list(pool.map(post, range(24)))
        events = [json.loads(c.args[0]) for c in log.call_args_list]
        assert len(events) == len({e["trace_id"] for e in events}) == 24
        index = {e["trace_id"]: e for e in events}
        for r in results:
            e = index[r["trace_id"]]
            assert e["lock_mode"] == ("split" if split else "global")
            assert e["lock_wait_ms"] == r["lock_wait_ms"]
            assert sum("wait_ms" in n for n in e["nodes"]) == (2 if split else 0)
            assert "FT17" not in json.dumps(e)


def test_pipeline_overlap():
    store = Store()
    retrieving, encoding = Event(), Event()
    embed, find = store.embed, store.find

    def second(text):
        if retrieving.is_set():
            encoding.set()
        return embed(text)

    def first(*args):
        retrieving.set()
        assert encoding.wait(4)
        return find(*args)

    store.embed, store.find = second, first
    with TestClient(create_app(lambda: store, split_locks=True)) as client:
        def post():
            return client.post("/assist", json={"question": "What is the current FT17 Base gap?"})
        with ThreadPoolExecutor(2) as pool:
            one = pool.submit(post)
            assert retrieving.wait(4)
            two = pool.submit(post)
            assert one.result().status_code == two.result().status_code == 200


def test_error_release_and_redaction():
    store = Store()
    with TestClient(create_app(lambda: store, split_locks=True)) as client, \
            patch("engineering.api.logger.info") as log:
        store.fail = True
        q = {"question": "What is the current FT17 Base gap?"}
        assert client.post("/assist", json=q).status_code == 500
        store.fail = False
        assert client.post("/assist", json=q).status_code == 200
        assert client.post("/assist", json={"question": "sensitive", "extra": 1}).status_code == 422
        assert client.post("/assist", json={"question": "Review notes:\nReleased sensitive\nApproved sensitive"}).status_code == 200
        events = [json.loads(c.args[0]) for c in log.call_args_list]
        assert [e["status"] for e in events] == [500, 200, 422, 200]
        assert events[-1]["review_reason"] == "multiple_claims"
        assert "sensitive" not in json.dumps(events)
