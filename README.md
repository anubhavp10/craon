# Spool

Ask questions about selected local images, audio and short video. Open a citation to inspect an image or seek to the supporting moment. This is a single-user localhost application.

## Start

Run `docker compose up --build` from this folder with Docker Desktop running. Open [Spool](http://127.0.0.1:3000) when the web service is ready. MongoDB stores the library and chat history, Redis caches observations and answers, and a volume holds the media.

For full multimodal inference, copy .env.example to .env and set GEMINI_API_KEY before starting Compose. Override GEMINI_MODEL if needed. Without a key the app starts in local mode. It measures average colors in images and the first minute of video at one sample per second. Speech, object recognition and general questions require the key.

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

Choose up to five files totaling 12 MiB per question. Use JPEG, PNG, WebP, MP4, WebM, WAV, MP3 or M4A. Clips can be up to three minutes. Playback depends on browser codec support. Selecting identical content twice reuses the first imported name.

## Architecture

Next.js and TypeScript proxy requests to FastAPI. Files are validated with Pillow and FFmpeg and saved under a content digest. Chat turns reference immutable local IDs. The LangGraph workflow checks scope, routes to clarification, local inspection or Gemini, then validates source numbers and timestamps. The backend resolves citations and serves seekable media. History uses the last four turns for the same thread and ordered selection.

Approved requests send selected bytes inline with the question and scoped history to Gemini. Originals stay in local storage. Keep this app on a trusted machine. The approval dialog is a user interaction in a single-user app and the API trusts the local caller. The service runs inference during the request. A server crash can interrupt a pending call. Citation validation checks bounds, and human review is needed to assess semantic support.

## Evaluation

Run these commands with backend packages installed from requirements.txt.

~~~sh
python -m pytest -q
python evaluate.py
~~~

The offline evaluation runs five cases three times against isolated storage. It checks colors, video transitions, source membership, time offsets, clarification and abstention. The local run passed all 15 cases with a 57.1 ms median and 216.7 ms maximum question time. Import took 386.4 ms. These are in-process API measurements with cached dependencies and local color analysis. They exclude network and cloud model time. Run python fixture.py to regenerate the synthetic samples.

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

Call list_media and pass returned IDs to ask_media with a question. This trusted client can list the library and run offline queries. Remote requests return approval_required and must be asked in the web app. The API schema is at http://127.0.0.1:8000/docs.


