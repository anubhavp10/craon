# Craon | Backend design and release checks

**Status** — Proposed design for a single user on one machine. This is the implementation contract for the backend in [the delivery plan](IMPLEMENTATION_PLAN.md). All limits below are initial settings to test. The release checks are pending.

## 1. The first decision

Keep one Python codebase and run it as two processes. FastAPI accepts requests and serves results. A worker runs LangGraph and media processing. Closing a tab, reconnecting an MCP client or restarting FastAPI should have no effect on an accepted job.

MongoDB owns durable state. Local named volumes hold the bytes. Redis speeds up dispatch and retrieval. A lost Redis notification should cost a couple of seconds, never a lost question. Keep the API out of the model execution path so a slow transcription cannot block playback or approval.

~~~mermaid
flowchart LR
    Web[Next.js] --> API[FastAPI]
    Client[MCP client] --> MCP[MCP adapter]
    MCP --> Commands[Shared application services]
    API --> Commands
    Commands --> DB[(MongoDB)]
    Commands --> Disk[(Local media)]
    Commands --> Redis[(Redis)]
    DB <--> Worker[Worker and LangGraph]
    Redis --> Worker
    Disk --> Worker
    Worker --> Gate[Permission and budget check]
    Gate --> Provider[Cloud inference]
~~~

Run the same backend image with different entry points. Put FFmpeg and FFprobe in the image. Publish only the web and API ports on loopback. Choose one provider after a small real test of image detail, timed speech, structured answers and direct inference without cloud file storage. Pin the working model identifiers and dependencies. Keep the model key in the worker only.

## 2. Guarantees and owners

| Rule | Where to enforce it | What would break it |
| --- | --- | --- |
| One accepted question produces at most one visible final turn | Unique request key, active turn constraint and conditional final write | Browser retries, two tabs, worker restart |
| Every outbound inference fits the approved scope | Single provider adapter with a fresh permission check for each dispatch | A graph node calling an SDK directly, broader context on retry |
| A citation always belongs to the selected source version | Server checks the run's evidence set and resolves immutable references | Model invents a time, old cache hit, selection changes |
| A stopped worker cannot overwrite a newer attempt | Lease generation required on every durable result write | Late network response, long decode, process pause |
| Lost connections cannot lose completed work | Persist the final response before publishing it | SSE disconnect, Redis flush, restart |
| Missing analysis stays visible | Track coverage for each file and modality | A failed audio track looks like silence |

## 3. Persistence and concurrency

Keep the critical transitions inside one MongoDB document per operation. MongoDB supports atomic single-document writes. Include the expected state and version in each write filter. A zero-match update means another operation won. Reload and return the existing outcome or a conflict. [MongoDB atomicity reference](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/)

| Collection | Stored fields and indexes |
| --- | --- |
| media | Workspace, opaque media ID, display name, digest, local key, validated metadata, status, upload request key. Unique workspace plus request key. |
| units | A bounded piece of analysis, such as one audio chunk or frame batch. Unique workspace, content digest, track, interval, extraction version, model, prompt and settings. Store compact observations and source offsets together with job state. |
| threads | Workspace, thread ID, selected media IDs and revision. A thread is a container for turns. |
| runs | Question, parent turn, immutable selection and versions, graph cursor, approval, attempt metadata, deadlines, retrieved evidence IDs, final answer and revision. Unique workspace plus client request key. Partial unique index on workspace and thread where active is true. Index history by workspace, thread and creation order. |
| operations | Remote request fingerprint, owning run or unit, attempt, provider reference if available, result or error, and dispatch state. Unique logical operation ID. |

Use indexed due times on runs and units. Use database time for lease decisions. Return acceptance only after the configured durable write succeeds. Store a completed turn directly on its run. History reads ordered runs, avoiding a second message insertion that could fail after completion. Keep binary data and unbounded transcripts outside the run document.

**Example race.** Two tabs send the same question. Each logical submission carries a stable client-generated key. The winner inserts the run. On a duplicate, look up the same key and compare the normalized request, including thread, parent turn, selection and question. A match returns the original run. A different payload with the same key returns 409. A different key on a busy thread returns the active run ID with 409. Require the expected parent turn and recheck it after acquiring the active slot, before scheduling any work, to catch stale follow-ups.

## 4. Execution and recovery

### Durable work

1. Insert a queued record in MongoDB. Best-effort publish its ID to Redis with a short timeout. Workers scan due work on startup and every two seconds even when Redis is healthy.
2. Atomically claim one eligible job. Increment a generation counter, record the owner and give it a 60-second lease. Renew every 15 seconds from a separate task. Keep media subprocesses off the event loop. Bind each remote unit to one authorizing run. A second run may wait for completed evidence. If the first is cancelled, the second must obtain its own permission before taking over unfinished analysis.
3. Check the owner, generation, unexpired lease and expected state on every transition. A worker that loses ownership stops scheduling calls and discards stale writes. Reclaim expired work only after checking the operation ledger.
4. For local work, write to attempt-specific paths, then publish a validated immutable reference in the winning update. Remove orphaned temporary artifacts after a grace period. For remote work, use the protocol below.
5. Release the lease while awaiting approval, a dependency or a retry deadline. Recheck dependencies from durable state. Reserve capacity for chat when media processing is busy.

### Remote requests and ambiguous failures

The provider and database cannot commit together. A crash after dispatch can leave the backend unsure whether a billable call completed.

| Recorded state | Recovery action |
| --- | --- |
| Prepared | Check current authorization, deadlines and budget. Atomically claim dispatch once. |
| Dispatching, worker lost or response timed out | Reconcile using a documented provider lookup or idempotency guarantee when available. Otherwise mark outcome unknown and show a user-controlled retry with possible extra cost. |
| Completed | Reuse the stored result and resume the next graph step. |
| Explicit rejection with guaranteed non-execution | Retry only transient rejections within the remaining budget. Respect the provider's retry delay. |
| Invalid credentials, unsupported input or exhausted budget | Fail with a specific actionable error. Preserve existing evidence and previews. |

Disable hidden SDK retries. Use a stable operation ID per logical call and persist the response before advancing the graph. A new worker must check the existing operation before calling again. A user-authorized retry of an uncertain request gets a new attempt ID and retains the old audit record. Cancellation blocks future dispatches once accepted. An already dispatched request may finish. Its result must never turn a cancelled run into a completed one.

### Run lifecycle

| Current state | Permitted next states |
| --- | --- |
| queued | running, cancelled, failed |
| running | waiting_approval, waiting_media, retry_due, outcome_unknown, answered, clarify, insufficient_evidence, failed, cancelled |
| waiting_approval | queued, denied, expired, cancelled |
| waiting_media | queued, failed, cancelled |
| retry_due | queued, failed, cancelled |
| outcome_unknown | queued after explicit retry or reconciliation, failed, expired, cancelled |

Every other state is terminal. Clear the active flag and lease in the same write that records the outcome. Clarification ends the current turn and the next turn references it. Expire abandoned approvals and uncertain outcomes. Bound every dependency wait. Keep a visible cancel action for every active state.

## 5. LangGraph, authorization and evidence

Use a small graph with typed state and a bounded loop. Save a compact application checkpoint on the run at each step boundary. The worker invokes the graph from that cursor. A node requesting approval returns a pending action and stops. Resume from the persisted next step once authorized. This uses one durable source of truth for approvals. If native LangGraph interrupts are used instead, keep side effects out of the replayed part of the node. [LangGraph interrupt behavior](https://docs.langchain.com/oss/python/langgraph/interrupts)

1. **Scope.** Authenticate the caller and freeze the selected IDs, analysis versions and relevant conversation references. Filter history by source permissions. If the user deselected a referenced file, ask whether to include it again. Never use a cached result to bypass scope.
2. **Permission.** Local parsing may run immediately. Before any remote call, including a planner call, build a disclosure of provider, purpose, media versions, data types, question and history scope. Show a preview and a maximum call budget. Use an opaque action ID tied to this run, revision and immutable scope. Approve once for the displayed batch. Any expansion creates a fresh action. A denial ends the action with zero dispatches for that scope.
3. **Route.** Use deterministic filename and time filters first. Allow LangGraph to select a typed search, inspection, clarification or abstention. Only the application can resolve IDs or decide permissions. No arbitrary paths, shell commands or URLs from the model.
4. **Retrieve.** For short media, search local transcripts, visible text and descriptions. Include candidates from each required file and neighboring evidence around a temporal hit. An action needs evidence of change. Request more frames when the initial sample misses the transition. Stop after two retrieval rounds.
5. **Validate.** Accept structured claim text and evidence IDs only. Check membership in the authorized retrieval set, version, modality, valid offsets and required source coverage. Resolve names and time ranges from local records. For an exact quote check the transcript. For a comparison require support for both sides. Retry malformed output once within the approved budget. If a central claim fails, abstain.
6. **Publish.** Commit one final response, citations, coverage and terminal state together. Stream progress first and publish the answer after validation. Keep the source versions referenced by earlier turns accessible after reanalysis.

Example response contract using illustrative evidence

~~~json
{
  "status": "answered",
  "claims": [
    {"text": "The memo requests the red mug.", "evidence_ids": ["e1"]},
    {"text": "The video shows it going into the box.", "evidence_ids": ["e2"]}
  ],
  "citations": [
    {"id": "e1", "media_id": "m1", "kind": "speech", "start_ms": 1200, "end_ms": 3400},
    {"id": "e2", "media_id": "m2", "kind": "visual_interval", "start_ms": 6000, "end_ms": 9000}
  ]
}
~~~

Use no timestamps for still images. Enforce 0 ≤ start < end ≤ duration for intervals. Normalize time to the playback timeline, including chunk offsets, variable frame rates and nonzero source start times. A valid link can still support the wrong claim. Check the meaning against hand-labelled fixtures during evaluation.

## 6. Media handling

- Start with 5 files per selection, 100 MiB per file, 3 minutes per timed file and 20 megapixels per still. Set a decoded video resolution limit and a total extracted-frame budget. Adjust from real fixture measurements. Enforce limits while streaming even when length is absent.
- Stream to temporary storage on the same volume. Validate the actual container, tracks and codecs. Limit decode time, memory and subprocess output. Run the decoder as a non-root user with local input only. Use argument arrays and fixed options. Ignore embedded external references. Explicitly handle silent videos and audio-only containers.
- Reserve a media record, then finalize the local file with a same-volume rename and mark it ready. On restart, reconcile interrupted reservations against the expected digest and length. A missing blob must show as unavailable. Never silently substitute another file with the same name.
- Use immutable observations keyed by content and pipeline version. Map observations to selected media IDs at retrieval so duplicate content under different filenames cites the requested file. Track visual and speech coverage separately. If one track fails, answer only questions supported by the healthy track and disclose missing coverage.
- Verify seeking against the real demo browser. Test the first byte, suffix ranges, invalid ranges and seeking near the end. Restrict the initial codec list to what the viewer can actually play. Provide a clear per-file rejection for unsupported inputs.

## 7. Public contract

| Entry point | Required behavior |
| --- | --- |
| POST /media | One file per request, client request key and expected digest. Verify digest on the server. Return a media ID and current state. |
| GET /media/{id} and GET /media/{id}/content | Authorize both metadata and bytes. Support seeking with 206 and unsatisfiable ranges with 416. |
| POST /threads and GET /threads/{id} | Create and read the ordered conversation, including pending actions. |
| POST /threads/{id}/runs | Require Idempotency-Key, expected parent, question and selected IDs. Return 202 with the durable run ID. |
| GET /runs/{id} and GET /runs/{id}/events | Return a snapshot or stream versioned snapshots. On reconnect send the current revision and ignore older updates. Polling remains available. |
| POST /runs/{id}/decision | Web session only. Match action ID, revision, scope and expiry. The same decision is idempotent. A conflicting decision returns 409. |
| POST /runs/{id}/cancel and POST /runs/{id}/retry | Apply conditional transitions. Require explicit acknowledgement for an uncertain remote retry. |
| MCP list_media, ask_media, get_run | Use the same application services, scoped workspace and request keys. Return the run ID immediately. Approval happens in the web UI. |

Use a local browser session with origin validation for writes and a separate scoped MCP token. Restrict allowed origins and hosts. Make inaccessible media indistinguishable from missing media to callers. Never expose storage paths. Validate both HTTP and MCP payloads with the same typed models.

Return stable error codes, a short user message, request ID and retryability. Use 413 for oversized input, 415 for unsupported media, 422 for invalid content, 409 for conflicting state and 503 for unavailable durable storage. Surface asynchronous failures on the run. A request that missed its acknowledgement can be safely repeated using the same key and payload.

## 8. Operations

Use a single Compose command after key setup. Pin compatible package versions and build from lockfiles. Run an idempotent startup step for indexes and storage checks. Test the chosen provider on real fixtures before committing to the stack.

| Condition | User-visible behavior |
| --- | --- |
| Redis unavailable | Continue via MongoDB polling and uncached reads. Report degraded performance. |
| MongoDB unavailable | Stop accepting work and dispatching new calls. Return a retryable error. Reconcile in-flight operations after recovery. |
| Worker offline | Keep history and previews available. Show delayed processing from the worker heartbeat and allow cancellation. |
| Missing model key | Explain the required setting before analysis. Keep local preview and offline tests usable. |
| Disk full | Reject affected uploads, release temporary bytes where possible and preserve completed media. |
| Client disconnected | Continue the accepted run. Reconnect to the persisted snapshot. |

Expose liveness for process health and readiness for MongoDB, indexes and volume access. Report Redis, worker heartbeat and model configuration separately. A readiness check must never spend model credits. Log request ID, run ID, phase, elapsed time, retry count, provider status and error code. Exclude raw media, transcripts, prompts, local paths and secrets.

## 9. Release checks

Run these against a disposable Compose project. Use a fake provider that records outbound calls and can pause or fail at specific boundaries. Then exercise real inference separately. Every row is pending until there is a recorded result.

| ID | Fault or scenario | Required observation |
| --- | --- | --- |
| R01 | Start from a fresh checkout with empty volumes | One documented startup command, healthy API and worker, working preview. |
| R02 | Submit the same run 20 times concurrently | One run ID, one final turn, one execution per logical operation. A conflicting payload returns 409. |
| R03 | Ask two different questions on the same parent simultaneously | One accepted, one conflict, no interleaved conversation. |
| R04 | Stop Redis before enqueue, restart during processing | The worker finds the run and finishes once. |
| R05 | Kill the worker after the provider accepts a call, before result storage | Recovery reconciles or shows uncertainty. Zero blind resends. |
| R06 | Pause a worker beyond lease expiry and let a second claim succeed | A late first worker cannot overwrite the winner. |
| R07 | Restart at approval, deny, replay an approval, then change selection | Denied scope produces zero outbound calls. Stale decisions cannot authorize new data. |
| R08 | Stop MongoDB during a final write and reconnect | One recoverable outcome. No phantom success or duplicate turn. |
| R09 | Disconnect SSE before completion, reload after restart | Same answer and working citations appear exactly once. |
| R10 | Mix valid, corrupt, oversized, silent and duplicate files | Per-file results, correct aliases, no lost healthy files, no indefinite pending state. |
| R11 | Return invented IDs, invalid intervals or citations to unselected files | Zero invalid links reach the user. A failed repair gives an explicit abstention. |
| R12 | Ask a comparison with one failed track, then inspect a short event | Missing coverage is disclosed. The agent narrows the interval or acknowledges uncertainty. |
| R13 | Ask via a separate MCP client and attempt to use an unshared ID | Shared queries work. Private data and approval controls remain inaccessible. |
| R14 | Cancel queued work and interrupt an active dispatch | No new work after cancellation. Late responses cannot publish an answer. |
| R15 | Run the fixture suite with the real provider and open each source | Record factual accuracy, citation support, time error, ingestion, cold and warm latency, and call counts. |
| R16 | Interrupt upload after the local rename, then simulate low disk space | Restart reconciles the file or reports failure. Existing media stays readable. |

Before recording, run formatting and lint checks, strict type checks, unit and integration tests, the browser playback test, the external MCP smoke test, a clean production build and the live evaluation. Fail on unexpected warnings, unhandled exceptions, stuck runs, broken citations, permission failures or secret exposure. Keep a recorded pass or failure for each gate with the tested revision and environment. Fix the cause of a warning instead of globally suppressing it.

## 10. First implementation milestone

Build R01, R02, R07, R09 and R11 for one image with a fake provider, then repeat the happy path with a real provider. Verify that a fresh process can recover the pending decision and open the persisted image citation. Add timed media and cross-file search only once this path works. The highest-value early fault injection is killing the worker during a remote request, before hidden retry behavior spreads to every modality.
