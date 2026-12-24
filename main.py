import hashlib
import os
import subprocess
import time
from io import BytesIO
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from PIL import Image
from pydantic import BaseModel, Field, SecretStr

import agent
import storage
import vision

app = FastAPI(title="Spool", version="1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "api", "testserver"])
LIMIT = 256 * 1024 * 1024
TYPES = {"video/mp4", "video/webm", "audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp4", "audio/webm"}


@app.get("/library")
def library():
    return {"files": storage.records("media"), "turns": storage.records("turns"),
            "cloud": bool(agent.KEY), "model": agent.MODEL if agent.KEY else "Local vision",
            "vision": vision.ready(), "provider": agent.MODEL}


@app.post("/media")
def add(file: UploadFile, background: BackgroundTasks):
    name = (file.filename or "untitled").replace(chr(92), "/").split("/")[-1][:160]
    temp = storage.ROOT / uuid4().hex
    mime = file.content_type or ""
    if mime in ("", "application/octet-stream"):
        import mimetypes
        mime = mimetypes.guess_type(name)[0] or ""
    duration = None
    try:
        digest_hash = hashlib.sha256()
        size = 0
        with temp.open("xb") as out:
            while chunk := file.file.read(1024 * 1024):
                size += len(chunk)
                if size > LIMIT:
                    raise HTTPException(413, "Choose a file up to 256 MiB.")
                digest_hash.update(chunk)
                out.write(chunk)
        digest = digest_hash.hexdigest()
        path = storage.ROOT / digest
        if mime.startswith("image/"):
            with Image.open(temp) as image:
                if image.format not in ("JPEG", "PNG", "WEBP") or image.width * image.height > 20000000:
                    raise HTTPException(415, "Use JPEG, PNG or WebP up to 20 megapixels.")
                mime = Image.MIME[image.format]
                image.load()
        elif mime in TYPES or mime in ("video/quicktime", "video/x-matroska", "video/x-msvideo", "video/x-m4v", "video/mpeg", "audio/ogg", "audio/flac", "audio/aac"):
            duration, video = agent.probe(temp)
            if video != mime.startswith("video"):
                raise HTTPException(422, "The clip tracks do not match its type.")
            if video and mime not in ("video/mp4", "video/webm"):
                vision.transcode(temp)
                mime = "video/mp4"
            if mime == "audio/x-wav":
                mime = "audio/wav"
        else:
            raise HTTPException(415, "Unsupported type. Choose an image, audio or video clip.")
        if not path.exists():
            temp.replace(path)
    except (ValueError, Image.DecompressionBombError, subprocess.TimeoutExpired) as exc:
        raise HTTPException(422, "Invalid or unreadable media.") from exc
    except OSError as exc:
        raise HTTPException(422, "Cannot read or store this file. Check the file and available space.") from exc
    finally:
        temp.unlink(missing_ok=True)
    item = {"id": digest, "name": name, "type": mime, "duration": duration,
            "size": path.stat().st_size, "created": time.time_ns()}
    storage.insert("media", item)
    record = storage.records("media", digest)[0]
    background.add_task(vision.prepare, record)
    return record


def media(key):
    found = storage.records("media", key)
    if not found or not (storage.ROOT / key).is_file():
        raise HTTPException(404, "Source unavailable. Reimport the file.")
    return found[0]


@app.get("/media/{key}")
def playback(key: str):
    item = media(key)
    return FileResponse(storage.ROOT / key, media_type=item["type"],
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private"})


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1500)
    ids: list[str] = Field(min_length=1, max_length=5)
    thread: str = Field(default="default", max_length=80)
    approved: bool = False
    api_key: SecretStr | None = Field(default=None, exclude=True)
    use_local: bool = False
    request_id: str = Field(default_factory=lambda: uuid4().hex, max_length=100)


@app.post("/ask")
def ask(body: Question):
    if not body.question.strip() or len(set(body.ids)) != len(body.ids):
        raise HTTPException(422, "Ask a question and select distinct files.")
    existing = storage.records("turns", body.request_id)
    if existing:
        turn = existing[0]
        if [turn["thread"], turn["ids"], turn["question"]] != [body.thread, body.ids, body.question]:
            raise HTTPException(409, "Request ID already used.")
        return turn
    files = [media(key) for key in body.ids]
    history = [[t["question"], t["answer"]] for t in storage.records("turns")
               if t["thread"] == body.thread and t["ids"] == body.ids][-4:]
    result = agent.assistant.invoke({"question": body.question, "files": files, "history": history,
                                     "approved": body.approved, "use_local": body.use_local,
                                     "api_key": body.api_key})["result"]
    turn = {"id": body.request_id, "thread": body.thread, "question": body.question, "ids": body.ids,
            "created": time.time_ns(), **result}
    storage.insert("turns", turn)
    return storage.records("turns", body.request_id)[0]
