from fastapi.testclient import TestClient
import pytest
import main
import agent
import storage
import vision
import fixture

client = TestClient(main.app)


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setattr(vision, "URL", "")
    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "mongo", None)
    monkeypatch.setattr(storage, "cache", None)
    monkeypatch.setattr(agent, "KEY", "")
    fixture.generate(tmp_path)
    ids = []
    for name, mime in [("warm.png", "image/png"), ("cool.png", "image/png"), ("switch.mp4", "video/mp4")]:
        res = client.post("/media", files={"file": (name, (tmp_path/name).read_bytes(), mime)})
        assert res.status_code == 200, res.text
        ids.append(res.json()["id"])
    return ids


def test_visual_evidence_uses_sample_times(library, monkeypatch):
    import json
    from types import SimpleNamespace

    monkeypatch.setattr(vision, "URL", "http://vision:8080")
    calls = []

    def answer(url, **settings):
        calls.append(url)
        content = settings["json"]["messages"][-1]["content"]
        pictures = [part for part in content if part["type"] == "image_url"]
        assert len(pictures) == 1
        reply = {"answer": "The last frame is blue.", "frame": 9}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
            "choices":[{"message":{"content":json.dumps(reply)}}]})

    monkeypatch.setattr(vision.httpx, "post", answer)
    response = client.post("/ask", json={"question":"What happens at the very end?", "ids":[library[-1]]})
    assert response.status_code == 200, response.text
    citation = response.json()["citations"][0]
    assert citation["id"] == library[-1]
    assert 3.7 <= citation["second"] < 4
    assert len(calls) == 1


def test_event_timing_walks_back_to_onset(library, monkeypatch):
    import json
    from types import SimpleNamespace

    monkeypatch.setattr(vision, "URL", "http://vision:8080")

    def answer(url, **settings):
        # A small model often picks the last frame showing the new state rather than its onset.
        reply = {"answer": "The screen turns blue when panel 9 is shown, at the end of the video.", "frame": 9}
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
            "choices":[{"message":{"content":json.dumps(reply)}}]})

    monkeypatch.setattr(vision.httpx, "post", answer)
    result = client.post("/ask", json={"question":"When does the screen turn blue?", "ids":[library[-1]]}).json()
    assert result["status"] == "answered"
    assert "panel" not in result["answer"].lower()
    assert result["answer"].startswith("The screen turns blue.")
    # The clip switches at 2.0s, so the cited interval must start on the last red frame just before it.
    assert 1.5 <= result["citations"][0]["second"] < 2


def test_key_stays_out_of_history(library, monkeypatch):
    calls = []

    def fake(state):
        calls.append(state["api_key"].get_secret_value())
        return {"answer":"Two files.", "status":"answered", "citations":[{"source":1}, {"source":2}]}

    monkeypatch.setattr(agent, "infer", fake)
    query = {"question":"How many files?", "ids":library[:2], "api_key":"temporary-demo-key"}
    assert client.post("/ask", json=query).status_code == 403
    assert not calls
    response = client.post("/ask", json={**query,"approved":True})
    assert response.status_code == 200
    assert calls == ["temporary-demo-key"]
    assert "temporary-demo-key" not in client.get("/library").text


def test_colors_and_playback(library):
    request = {"question": "Compare colors", "ids": library, "request_id": "one"}
    result = client.post("/ask", json=request).json()
    assert "red" in result["answer"] and "blue" in result["answer"]
    assert result["citations"][-1] == {"id": library[-1], "second": 2}
    assert client.get("/media/"+library[-1], headers={"Range":"bytes=0-9"}).status_code == 206
    assert client.post("/ask", json=request).json() == result
    assert len(client.get("/library").json()["turns"]) == 1
    assert client.post("/ask", json={**request, "question":"Other"}).status_code == 409


def test_consent_and_invalid_source(library, monkeypatch):
    calls = []
    def fake(state):
        calls.append(True)
        return {"answer":"Unsupported", "status":"answered", "citations":[{"source":4}]}
    monkeypatch.setattr(agent, "KEY", "test")
    monkeypatch.setattr(agent, "infer", fake)
    request = {"question":"Summarize", "ids":library}
    assert client.post("/ask", json=request).status_code == 403
    assert not calls
    result = client.post("/ask", json={**request, "approved":True}).json()
    assert result["status"] == "unknown" and not result["citations"]
    assert calls == [True]


def test_validation_and_clarification(library):
    assert client.post("/media", files={"file":("bad.png", b"bad", "image/png")}).status_code == 422
    assert client.post("/ask", json={"question":"What is it?", "ids":library}).json()["status"] == "clarify"
    assert client.post("/ask", json={"question":"How much?", "ids":library}).json()["status"] == "unknown"
    assert client.post("/ask", json={"question":"Describe", "ids":["missing"]}).status_code == 404
