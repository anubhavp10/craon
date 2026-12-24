# Craon multimedia assistant | Implementation plan

## 1. What the brief requires

The product and engineering requirements are on page 2. Page 3 specifies the submission. The remaining sections of this plan are proposed implementation choices, estimates and acceptance criteria.

| Requirement | What a reviewer should be able to verify |
| --- | --- |
| Multiple local images, videos and audio files | Select a mixed batch, ask about one file or compare several. No upload to cloud storage. Cloud AI inference is expected. |
| Fast, accurate, cited answers | Open an image or jump to the relevant moment in audio or video from each answer. |
| Conversation | Ask a follow-up after restarting the app. |
| Backend and agent | FastAPI, MongoDB, Redis and LangGraph all have working roles. The agent can search, ask for clarification, acknowledge missing evidence and request human approval. |
| External MCP client | Connect from a separate client and use the assistant. |
| Interface | A small, thoughtful Next.js app written in TypeScript. |
| Quality | Commit a few sample files and repeatable tests and evaluations for correctness and speed. Include a short architecture README. |
| Delivery | Git repository, one command to run locally, no committed secrets and a demo of five minutes or less. |

The brief leaves the deadline, model provider, formats, file limits, evaluation thresholds and MCP surface open. It explicitly favors a small finished product. It also marks the assignment confidential. Keep the repository private and share it with the reviewers through the agreed channel.

## 2. The demo that drives the build

Use three tiny, self-recorded fixtures. Set up a desk with a red mug, a blue notebook and a small box. Photograph the starting arrangement. In a short video move the mug into the box, leaving the notebook on the desk. Record a separate voice memo saying which object should be packed and why. Write down the actual times after recording.

Ask **“Did I pack the item requested in the memo?”** A strong answer identifies the requested item with a playable voice citation and shows the move with a video citation. Follow with **“What was beside it before the move?”** The photo should open directly. Then ask **“How much did it cost?”** to demonstrate insufficient evidence. This one scene exercises speech, vision, temporal reasoning, references across turns and restraint.

Build one image question all the way through to a clickable citation first. Then add the memo, then the video. Use the same evidence format throughout.

## 3. Architecture and data boundaries

Use the [backend design and release checks](BACKEND_DESIGN.md) for the detailed execution model, interfaces and failure cases.

Assume a single person running the app on their own computer. Use Docker Compose with a Next.js web app, FastAPI, one Python worker using the same backend image, MongoDB and Redis. Put the LangGraph workflow and MCP adapter in the backend. Keep the model provider behind a small interface for transcription, visual analysis and answer generation.

| Component | Responsibility |
| --- | --- |
| Next.js | File picker, selected scope, processing progress, conversation, approval and a media viewer. |
| FastAPI | Validate files, serve local media with range support for seeking, accept durable runs, stream progress and expose MCP. |
| Worker | Execute LangGraph, extract frames and audio, run approved analysis and persist evidence and answers. Bound concurrency so large files cannot starve chat. |
| MongoDB | Durable file metadata, evidence, messages, citations, approvals and graph checkpoints. Keep the thread ID stable across restarts. |
| Redis | Wake workers and cache short-lived retrieval results. Workers also scan MongoDB for due work so missed notifications recover automatically. |
| Local volume | Original bytes, thumbnails and extracted clips. Use a separate persistent volume for MongoDB. |

### Local media and cloud inference

1. Send browser-selected files to the local FastAPI service. Store a managed copy in a mounted local volume so playback works after restart. Document the extra disk usage. Bind published services to loopback and keep databases internal.
2. Validate actual media type, size and duration. Generate storage names on the server. Start with JPEG, PNG, MP4, WAV and MP3. Test the chosen codecs in the demo browser. Show the reason for each rejected file.
3. Before the first cloud analysis, show the provider, selected files and data types leaving the device. An approval covers only the displayed scope. Include questions, relevant conversation text and derived evidence where applicable. Allow cancellation. Keep an explicit distinction in the UI between local storage and remote inference.
4. Send only approved inputs directly for inference. Prefer resized images, selected frames and short audio chunks. Avoid provider file stores and public URLs. Check the chosen provider's data handling before making any retention claims. Keep keys server side and exclude media contents from logs.
5. If approval is denied, keep local previews usable and explain which analysis needs consent. Adding files or expanding the approved scope requires a new decision. Check approval in the worker and provider adapter as well as the UI.

## 4. Turn media into evidence

| Input | First pass | Targeted follow-up |
| --- | --- | --- |
| Image | Correct orientation, generate a thumbnail and extract visible objects, attributes and readable text. | Reinspect the original region for a specific label or small detail. |
| Audio | Extract timestamped speech segments and retain their original offsets. | Recheck the relevant clip for exact wording. Treat silence and unclear speech explicitly. |
| Video | Extract timestamped speech when present. Sample frames at scene changes and a fixed interval, initially every two seconds for short clips. | Inspect neighboring frames at higher frequency when timing matters. Report the observed interval if the exact instant is uncertain. |

Use FFprobe for media metadata and FFmpeg for extraction. Preserve presentation timestamps. A timestamp for speech comes from the transcript, a visual timestamp comes from the sampled frame. A caption on one frame cannot prove an action took place. For a move, retrieve the before and after observations and inspect the transition.

Compute a content hash and reuse analysis by content, pipeline version, model and settings. Keep the user's file identity separate so two identical files can still be cited by the name the user selected. Write results idempotently. Retry transient failures with a limit. Report unsupported, failed and partially analyzed files individually.

### Minimal records

- **Media** holds workspace ID, media ID, display name, local storage key, content hash, type, duration, analysis version and status by modality.
- **Evidence** holds a stable ID, media ID, kind, text or observation, optional start and end in milliseconds, frame reference and analysis version.
- **Thread and messages** hold selected media IDs, user turns, answer blocks with evidence IDs, resolved references and timestamps.
- **Graph state and approvals** hold thread and run IDs, pending action, exact scope, decision and resume state. Store job attempts and completed work separately so resuming cannot repeat a completed provider call unnecessarily.

Index evidence by workspace, media and time. Index messages by thread and sequence. Use a unique analysis key per processing unit to deduplicate retries.

## 5. Retrieval and agent behavior

Start with scoped text search over transcripts, visible text and descriptions, plus direct lookup by file or time. For a small collection, include a compact summary per selected file. Retrieve candidates per file for comparisons so one long transcript cannot crowd out the photo. Verify details against the source when precision matters. Measure missed paraphrases before adding embeddings.

1. **Resolve the question.** Before any remote reasoning, enforce the cloud permission check below. Load the active file selection, recent turns and prior citations. Resolve “it” or “that moment” to evidence. Ask a specific question if multiple interpretations would change the answer.
2. **Plan.** Use a structured LangGraph decision for direct evidence reuse, retrieval, further inspection or clarification. Authorize every tool against the selected files. Treat text found inside media as data.
3. **Check permission.** Pause with a durable interrupt before a sensitive action outside the approved scope. Resume with a decision tied to the same run and action. Reject expired or replayed decisions. A denial ends that action.
4. **Search and inspect.** Retrieve relevant evidence and request a narrower second pass if needed. Cap the search at two rounds initially. If a required file is pending or failed, say which one. Never interpret a processing failure as evidence that an event did not happen.
5. **Answer and verify.** Require structured claims with evidence IDs. Check that each ID came from this run's authorized evidence, exists and has valid timing. Resolve filenames and timestamps on the server. Retry invalid output once, then drop unsupported claims or abstain. Evaluate semantic support separately because a valid ID can still point to irrelevant content.
6. **Persist.** Save the final answer and citations before reporting completion. Clarification, denial and insufficient evidence are explicit states. Show any relevant checked sources and avoid invented citations when there is no factual answer.

## 6. API, MCP and UI

| Proposed interface | Behavior |
| --- | --- |
| POST /media and GET /media/{id} | Register one selected file per request with bounded batch concurrency in the UI. Return per-file status. |
| GET /media/{id}/content | Stream the authorized file for preview and playback. |
| POST /threads and GET /threads/{id} | Create or restore a conversation with its selection and evidence links. |
| POST /threads/{id}/runs and GET /runs/{id}/events | Start a question and stream progress, approval requests and validated answer blocks via server-sent events. |
| POST /runs/{id}/decision | Approve or deny the pending action and resume the graph once. |
| Local MCP endpoint | Expose list_media and ask_media. Return structured citations, thread ID and pending approval status. |

Use the same service functions and graph for both clients. Scope MCP to an explicitly shared workspace, require a local token and expose opaque IDs. Keep approval in the web UI. Provide an example client configuration with placeholders and a smoke test using a separate MCP client. A pending client can poll a read-only get_run tool for the result.

Use a single screen with a file list, chat and a preview that opens on citation click. Show selected scope, individual processing states, retry, and a concise approval dialog. A citation such as `packing.mp4 · 00:06–00:09` seeks to the source and highlights the interval. Preserve chat position on preview. Show progress immediately and stream factual text only once the associated citations pass validation.

## 7. Measurement and tests

Commit the three fixtures, a manifest with hand-checked expected facts and timestamps, the evaluator and a short results table. Include the media in the local repository's test fixtures using content you own and are comfortable sharing. Make live inference an explicit evaluation mode with cost and credential requirements documented.

| Case | Pass condition |
| --- | --- |
| Photo detail | Correct object and color, correct photo opens. |
| Spoken instruction | Correct item and reason, audio interval overlaps the actual line. |
| Visual change | Correct before and after, the video link shows the movement. |
| Cross-file match | Both the instruction and observed action have supporting evidence. |
| Follow-up after restart | Correct referent, earlier messages and working citations. |
| Ambiguous reference | Agent asks which item when both are plausible. |
| Unknown price | No invented amount or irrelevant supporting citation. |
| Denial and resume | Zero provider calls before approval or after denial. A repeated approval cannot repeat the action. |
| Partial failure | A corrupt file has a visible error and healthy files remain usable. |
| External client | Same evidence for the same scoped query, inaccessible IDs rejected. |

Use deterministic tests with a fake provider for routing, scope, citation validation, duplicate jobs, retries and approvals. Run integration tests with real MongoDB and Redis, including a restart during a pending approval. Add a browser test for image opening and timed playback. Run the live model separately against a small fixed set of roughly 12 questions. Include a case where an event is shorter than the frame interval.

Measure correct answers per answerable question, supported claims per factual claim, required sources found, valid citation links, timestamp error and correct clarification or abstention. Score facts with expected values and manually check the small set of citation links. Record failures and examples. Do not rely solely on the model grading itself.

Measure time from selection to ready, time from question to first verified answer and total response time separately. Report cold versus indexed queries, median and slowest time, sample count, model, machine, media lengths and provider calls. Repeat indexed questions three times and disclose cache settings. Aim for all links working, zero unauthorized calls, at least 9 of 10 answerable cases correct and a warm median under five seconds. These are proposed goals, not measured results or employer thresholds.

## 8. Build sequence and effort

Estimated focused work for one developer, assuming working model credentials and familiarity with the stack. The brief gives no deadline.

| Order | Hours | Exit check |
| --- | ---: | --- |
| 1. Record fixtures, define expected answers, check provider inputs and timestamps, start Compose | 3–4 | One command starts healthy services after key setup. |
| 2. Build image selection, approval, LangGraph question, persistence and preview | 5–7 | One real image answer opens its source after restart. |
| 3. Add worker, audio, video, deduplication and playback | 7–10 | Both timed sources seek correctly. Duplicate selection reuses work. |
| 4. Add cross-file search, follow-ups, clarification, abstention and recovery | 5–7 | The full desk scenario works, including denial and missing evidence. |
| 5. Expose MCP and finish UI states | 3–5 | An external client gets cited results under the same permissions. |
| 6. Evaluate, fix misses, verify fresh setup, write README and record | 5–7 | Another person can reproduce the demo and measurements. |

**Total estimate of 28–40 focused hours.** If time gets tight, reduce supported codecs and clip length, keep search simple and cut visual extras. Preserve all three modalities, citations, approval, MCP, persistence and real measurements.

## 9. Repository and handoff

Suggested layout

    apps/web/                 Next.js and TypeScript
    backend/app/              API, media processing, graph, MCP and storage
    backend/tests/            Unit and integration tests
    evals/                    Fixtures, expected answers, runner and results
    compose.yaml
    .env.example
    README.md

Give reviewers one startup command, `docker compose up --build`, after supplying the documented model key. Provide a deterministic offline test command and a separate live evaluation command. Test the instructions from a fresh checkout with empty volumes. Check that local media, generated outputs, credentials and the confidential brief are excluded from the submission. Include only intentional sample media.

Keep the README short. Cover prerequisites, startup, supported formats and limits, architecture, cloud data flow, approval, one MCP example, tests, measured results and known limitations. State that sparse frame sampling can miss short events and that speech transcription alone cannot identify arbitrary sounds.

### Demo script, 4 minutes 45 seconds

| Time | Show |
| --- | --- |
| 0:00–0:35 | Start locally, show the three files and the cloud processing decision. |
| 0:35–1:35 | Ask the packing question. Play the spoken request and seek to the video evidence. |
| 1:35–2:15 | Ask the follow-up, open the photo, reload the thread after a restart. |
| 2:15–3:05 | Show an ambiguous question, unknown price and denied analysis for a new selection. |
| 3:05–3:50 | Ask from an external MCP client and inspect the returned evidence. |
| 3:50–4:45 | Show recorded accuracy and latency, one failure case and the design tradeoff it exposes. |
