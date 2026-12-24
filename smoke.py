import sys
import subprocess
from time import sleep
import httpx


def check():
    api = subprocess.Popen([sys.executable, "-m", "uvicorn", "main:app", "--port", "8000"])
    web = subprocess.Popen(["node", "web/node_modules/next/dist/bin/next", "start", "web", "-H", "127.0.0.1", "-p", "3037"])
    try:
        for _ in range(45):
            if api.poll() is not None or web.poll() is not None:
                raise RuntimeError("Check available ports and server logs.")
            try:
                page = httpx.get("http://127.0.0.1:3037/", timeout=3)
                library = httpx.get("http://127.0.0.1:3037/api/library", timeout=4)
                if page.is_success and library.is_success and "files" in library.json():
                    print("Frontend and API proxy ready")
                    return
            except httpx.RequestError:
                pass
            sleep(1)
        raise RuntimeError("Startup timed out")
    finally:
        for process in (api, web):
            if process.poll() is None:
                process.terminate()
            process.wait()


if __name__ == "__main__":
    check()
