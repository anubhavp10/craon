import tempfile
from pathlib import Path
from time import perf_counter
from statistics import median
from fastapi.testclient import TestClient

import main
import storage
import agent


def evaluate():
    with tempfile.TemporaryDirectory() as folder:
        storage.ROOT = Path(folder)
        storage.mongo = storage.cache = None
        agent.KEY = ""
        with TestClient(main.app) as client:
            start = perf_counter()
            ids = []
            for path in sorted(Path("samples").iterdir()):
                kind = "video/mp4" if path.suffix == ".mp4" else "image/png"
                upload = client.post("/media", files={"file": (path.name, path.read_bytes(), kind)})
                ids.append(upload.raise_for_status().json()["id"])
            print(f"Import {(perf_counter()-start)*1000:.1f} ms")
            cases = [
                ("What color?", ids[:1], "answered", ["blue"], [None]),
                ("Describe the color changes", ids[1:2], "answered", ["red then blue"], [0,2]),
                ("Compare colors", ids, "answered", ["red", "blue"], [None,0,2,None]),
                ("What is it?", ids, "clarify", [], []),
                ("How much did it cost?", ids, "unknown", [], [])
            ]
            times = []
            for attempt in range(3):
                for question, selected, status, phrases, seconds in cases:
                    start = perf_counter()
                    turn = client.post("/ask", json={"question":question, "ids":selected}).raise_for_status().json()
                    times.append((perf_counter()-start)*1000)
                    assert turn["status"] == status and all(p in turn["answer"] for p in phrases), turn
                    assert [c["second"] for c in turn["citations"]] == seconds, turn
                    assert all(c["id"] in selected for c in turn["citations"])
            print(f"{len(times)} checks passed. Median {median(times):.1f} ms, max {max(times):.1f} ms.")


if __name__ == "__main__":
    evaluate()
