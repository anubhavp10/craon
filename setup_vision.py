"""Download and verify Spool's local vision weights."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import shutil
import subprocess
import urllib.request
import json


REPO = "Qwen/Qwen3-VL-2B-Instruct-GGUF"
MODEL = "Qwen3VL-2B-Instruct-Q4_K_M.gguf"
PROJECTOR = "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"
ROOT = Path(__file__).resolve().parent / "models"
PARTS = ROOT / "parts"
BLOCK = 16_000_000


def checksum(path):
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def install(entry, revision):
    name = entry["rfilename"]
    size = entry["size"]
    digest = entry["lfs"]["sha256"]
    target = ROOT / name
    if target.exists() and target.stat().st_size == size and checksum(target) == digest:
        print("Already verified", name)
        return

    def fetch(start):
        part = PARTS / f"{name}.{start}"
        stop = min(size, start + BLOCK)
        if part.exists() and part.stat().st_size == stop - start:
            return part
        temp = part.with_name(part.name + ".partial")
        for attempt in range(4):
            offset = temp.stat().st_size if temp.exists() else 0
            if offset == stop - start:
                break
            if offset > stop - start:
                temp.unlink()
                offset = 0
            result = subprocess.run([
                "curl.exe" if shutil.which("curl.exe") else "curl", "-fsSL",
                "--connect-timeout", "12", "--max-time", "140", "--range", f"{start+offset}-{stop-1}",
                f"https://huggingface.co/{REPO}/resolve/{revision}/{name}", "-o", str(part)+".chunk"])
            chunk = Path(str(part)+".chunk")
            if chunk.exists() and 0 < chunk.stat().st_size <= stop - start - offset:
                with temp.open("ab") as stream, chunk.open("rb") as data:
                    shutil.copyfileobj(data, stream)
                chunk.unlink()
            if not result.returncode and temp.exists() and temp.stat().st_size == stop - start:
                break
        if not temp.exists() or temp.stat().st_size != stop - start:
            raise RuntimeError(f"Incomplete range beginning at {start}. Rerun to resume.")
        temp.replace(part)
        return part

    with ThreadPoolExecutor(max_workers=8) as pool:
        chunks = list(pool.map(fetch, range(0, size, BLOCK)))
    assembled = ROOT / (name + ".download")
    with assembled.open("wb") as output:
        for chunk in chunks:
            with chunk.open("rb") as data:
                shutil.copyfileobj(data, output)
    if checksum(assembled) != digest:
        raise RuntimeError(f"Checksum mismatch for {name}. The model was not installed.")
    assembled.replace(target)
    print("Verified", name)


if __name__ == "__main__":
    PARTS.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(f"https://huggingface.co/api/models/{REPO}?blobs=true", timeout=30) as response:
        manifest = json.load(response)
    files = {item["rfilename"]:item for item in manifest["siblings"]}
    for filename in [MODEL, PROJECTOR]:
        install(files[filename], manifest["sha"])
