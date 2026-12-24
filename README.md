# Spool

Ask questions about selected local images, audio and video. Open a citation to inspect an image or seek to the supporting moment. This is a single-user localhost application.

## Local video demo on Windows

With Docker Desktop, curl and Python 3.11 or newer, run this in PowerShell.

~~~powershell
powershell -ExecutionPolicy Bypass -File .\demo.ps1
~~~

The first run downloads and verifies approximately 1.6 GB of Qwen3-VL weights. Later runs reuse them. Open [Spool](http://127.0.0.1:3000) and check the local model indicator before recording. For other platforms run `python setup_vision.py` then `docker compose -f compose.yaml -f compose.vision.yaml up --build -d`.

Local vision uses llama.cpp to inspect timestamped frames and images, tiled into numbered storyboards. Short events can fall between frames. Times refer to sampled evidence. For questions about when something happens, the model picks a frame showing the outcome and Spool walks back through visually identical earlier frames, then cites the interval between the last frame before the change and the first frame after it. For your first demo select only the relevant video, ask what happened and when, then click a citation. A cold run on CPU may take a few minutes. Redis reuses identical questions with the same selection and chat context.

## Start

Run `docker compose up --build` from this folder with Docker Desktop running. Open [Spool](http://127.0.0.1:3000) when the web service is ready. MongoDB stores the library and chat history, Redis caches observations and answers, and a volume holds the media.

For speech, audio and detailed multimodal inference, open Model settings and enter a Gemini key in the password field. The tab holds it in memory until refresh. Alternatively copy .env.example to .env and set GEMINI_API_KEY before starting Compose. Override GEMINI_MODEL if needed. Review and approve each external question. The base stack without local weights or a key only measures color.

**Windows shortcut** with Python 3.13 or 3.14, uv and Node 24 installed

~~~powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
~~~

This path uses SQLite and skips caching unless MONGO_URL and REDIS_URL are set. Set $env:GEMINI_API_KEY in the launching PowerShell session for remote analysis. The Windows shortcut reads the process environment. Open http://127.0.0.1:3038 and use Ctrl+C to stop.

## Try it in a minute

1. Drag the three files in samples into the workspace. Select them all.
2. Ask “Compare colors”. The warm image is red and the cool image is blue. The clip changes from red to blue at 00:02. Click its second citation and press play.
3. Ask “What is it?” with several files selected to see clarification. Refresh and open History.
4. With a key configured, select a short voice recording and ask “What did the speaker request?” Review the file list and cancel or allow once. A cancellation keeps processing local.

Select up to five files, each up to 256 MiB. Clips can be up to 30 minutes. MP4 with H.264 works well for demos. The backend also accepts WebM, MOV, AVI and MKV, common audio formats and JPEG, PNG and WebP. Some containers require conversion. Playback depends on browser codec support. Gemini receives compressed analysis copies for large files, subject to a shared 12 MiB inline budget before Base64 encoding. Very long clips or large combinations may require a smaller selection.

## Architecture

Next.js and TypeScript proxy requests to FastAPI. Files are validated with Pillow and FFmpeg and saved under a content digest. Chat turns reference immutable local IDs. The LangGraph workflow checks scope, routes to clarification, local inspection or Gemini, then validates source numbers and timestamps. The backend resolves citations and serves seekable media. History uses the last four turns for the same thread and ordered selection.

Approved requests send selected bytes inline with the question and scoped history to Gemini. Originals stay in local storage. Keep this app on a trusted machine. The approval dialog is a user interaction in a single-user app and the API trusts the local caller. The service runs inference during the request. A server crash can interrupt a pending call. Citation validation checks bounds, and human review is needed to assess semantic support.

## Evaluation

Run these commands with backend packages installed from requirements.txt.

~~~sh
python -m pytest -q
python evaluate.py
~~~

The offline evaluation runs five cases three times against isolated storage. It checks colors, video transitions, source membership, time offsets, clarification and abstention. The local run passed all 15 cases with a 29.3 ms median and 112.1 ms maximum question time. Import took 250.7 ms. These are in-process API measurements with cached dependencies and local color analysis. They exclude network and cloud model time. Run python fixture.py to regenerate the synthetic samples.

## External MCP client

Launch spool_mcp.py with Python from the installed environment using stdio. Set SPOOL_API to http://127.0.0.1:8123 for the Windows launcher. Compose uses port 8000. For example, use this configuration with absolute paths to your checkout.

~~~json
{
  "mcpServers": {
    "spool": {
      "command": "C:/path/to/project/.venv/Scripts/python.exe",
      "args": ["C:/path/to/project/spool_mcp.py"]
    }
  }
}
~~~

Call list_media and pass returned IDs to ask_media with a question. Pass local as true to keep analysis on the device even when a Gemini key is configured. This trusted client can list the library and run offline queries. Remote requests return approval_required and must be asked in the web app. The API schema is at http://127.0.0.1:8000/docs.


