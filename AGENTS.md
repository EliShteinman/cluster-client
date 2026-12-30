# AGENTS.md — how this code works and how to change it

Read this whole file before you touch anything. It replaces the conversation history you do not have. The pages in
`docs/` describe the service for its users; this file is for changing the code.

## What the service is

`cluster-client` runs inside every firewalled network. A **manager** (redis-enterprise-services, in another network)
sends it one HTTP request. cluster-client sends that request to the **target** named in it (today the Redis
Enterprise REST API of a cluster; tomorrow MongoDB, a metrics endpoint, any HTTP API) and returns the answer.

It is a simple pipe, simple on purpose, and technology-neutral:

- The manager owns all business logic. cluster-client never fixes or interprets an answer.
- The only intervention is so the answer passes the firewall (DataPower). Two files in `helm/files/` decide it:
  `response-schema.json` (the firewall's own schema) and `redacted-fields.json` (left out of explanations and of the
  failure file). Another technology changes only these files.
- The target's answer (status, headers, body) is returned **unchanged, byte for byte**.
- What the firewall would block, cluster-client rejects itself, with an error body that itself passes the firewall.
- Every failure says whether the call surely did not reach the target, or may have been done.
- FastAPI `/docs` is the owner's live contract. It is built from `app/consts.py`; keep it complete.

The chain: manager → NGINX (adds `authorization`) → DataPower (authenticates, checks every answer body against the
schema) → cluster-client → target. Diagrams: `docs/diagrams/` (PNG next to every `.drawio`), index in
`docs/README.md`.

## The request flow (the whole program)

`POST /` → `target_endpoint` (`app/routes/target_routes.py`) is the orchestrator. Read it first; every step is one
visible call. Diagrams: `docs/diagrams/happy-path.drawio.png` (the call that works), `docs/diagrams/flow.drawio.png` (every branch); every failure: `docs/failures.md`.

1. **Trace.** `FastAPIInstrumentor` (set up in `create_app`) continues the manager's `traceparent` or starts a trace.
   Requests to `QUIET_PATHS` get no span (`excluded_urls`).
2. **Access.** `require_access`, a route dependency, runs before the body is read. It passes only the value of
   `authorization` to `check_access` (`app/access.py`): scheme compared in any case, credentials in constant time.
   Wrong → `AccessDeniedError` → `access_denied_response` → **401** `unauthorized` + `www-authenticate`.
3. **Body.** `read_body` (`app/routes/read_request.py`, async) reads the raw bytes.
4. **Request.** `target_request_from` builds a `TargetRequest` (`app/models.py`; `method` and `url` have the own headers
   as aliases, so a validation error names the header) with the `x-target-*` headers without the prefix
   (`headers_for_target`). Then `refuse_unsendable_headers` refuses a header that is exactly `x-target-` or one of
   `REFUSED_TARGET_HEADERS`. Both → `invalid_request` (an `HTTPException`) → `refused_request_response` → **400**.
5. **Send.** `send_to_target` (`app/target_client.py`) runs `call_target` (`requests.request`, no redirects,
   `verify=False`) in a one-thread pool inside `copy_context()`, and waits at most `forwarding.timeout_seconds` (28).
   - waiting too long → `NoResponseError` (**504** `timeout`, maybe done);
   - a `requests` error → `classified_error`: a `ValueError` (refused before sending) → `InvalidTargetRequestError`
     (**400**); `was_not_sent` (a non-SSL `ConnectionError` wrapping `MaxRetryError`) → `ConnectionFailedError`
     (**502** `connection_failed`); anything else → `NoResponseError` (**504**).
   - the answer → `Answer` with `returned_headers` (without `RECOMPUTED_RESPONSE_HEADERS` and any `x-edge-*`).
6. **Check.** `check_response` (`app/rules/response_check.py`) returns nothing or raises `ResponseRejectedError`
   (**502** `response_rejected`). The answer itself is never changed.
   - empty body (e.g. 204) → not checked;
   - `required_json`: not JSON, or `NaN`/`Infinity` (`refuse_constant`) → rule `not_json`, field `$`;
   - `check_body`: the body must match one of `allowed_answers` (the objects of the schema's top `anyOf`, checked one by
     one: the errors of all of them together took hundreds of MB). If none, `closest_answer` picks the object with the
     smallest wrong share of the body (`wrong_share`), and only its `best_match` is explained: `rule` = the keyword, `field` = its
     `json_path`, `reason` from `redacted_explanation` (the same object on a copy without the redacted fields). The
     original message is logged at DEBUG;
   - a body too deep for Python (`RecursionError`) at either step → rule `too_deep`.
7. **Failure answer.** On any `RequestFailedError` from steps 5–6: `failed_request_answer` (`app/failures/answers.py`)
   builds the `FailureRecord` (`failure_record`, with `redacted_content`) and calls `logged_answer`, which writes the
   whole record at WARNING to `FAILURE_LOGGER` and builds the answer (`failure_body`, cut to `rules.error_limits`).
   Every error class holds its `FailureCode`; `STATUS_OF_FAILURE` holds the status of each code.
8. **Own answers.** Everything else goes through `app/failures/exception_handlers.py` and `own_failure_answer` to the
   same `logged_answer`: `refused_request_response` (`HTTPException`: bad header, 404, 405; keeps its status and
   headers), `access_denied_response`, `internal_error_response` (**500**, the error and its traceback, ERROR).
9. **Return.** `Response(content, status_code, headers)`; OpenTelemetry adds `traceresponse`.

## Startup

Diagram: `docs/diagrams/startup.drawio.png`.

1. `docker/entrypoint.py` builds `Settings()` from env and `.env`; `run_local.py` builds `NoEnvFileSettings` in code.
2. `create_app(settings)`: a `TracerProvider` of its own (never global), `FastAPIInstrumentor`,
   `QuietPathsMiddleware`, three exception handlers, `health_router`, `target_router`.
3. `serve` → `uvicorn.run` (`log_config=None`, no `server`/`date` headers).
4. `lifespan`: `configure_logging`, `start_telemetry`, `load_rules` (`app/rules/response_rules.py`):
   - `load_schema`: a JSON object, valid for the draft it declares (`validator_for`, `check_schema`);
   - `load_field_names`: a JSON list of field names;
   - `read_error_limits`: the limits of `field` and `reason` in `definitions.relay_error`, this service's own error body;
   - then `check_own_answers`: the largest error body the service can write passes the schema.
   Any failure is a `RuntimeFileError` and stops the start: a service that could write an error body the firewall
   blocks must not run. Today the limits are 256 (field), 256 (part), 256 (parts).
5. Shutdown: `stop_telemetry` (also when the start failed), `reset_logging`.

## File map

| File | Contents |
|---|---|
| `app/consts.py` | The fixed contract: header names and prefixes, refused and recomputed headers, `FailureCode`, `STATUS_OF_FAILURE`, rule names, health paths, `QUIET_PATHS`, logger name |
| `app/http_url.py` | `HttpUrlText` (the target URL) and `BaseUrlText` (the OTLP endpoint): one URL check |
| `app/config/` | What differs between environments: `settings.py` (`Settings`, `NoEnvFileSettings` and every section but logging), `logging.py`, `base.py` (`BaseConfig`) |
| `app/errors.py` | Every exception; a `RequestFailedError` subclass holds its `FailureCode` |
| `app/models.py` | `TargetRequest`, `Answer`, `FailureBody` (what is sent), `FailureDetails` → `FailureRecord` (what is logged), `HealthStatus` |
| `app/main.py`, `app/server.py`, `app/telemetry.py` | The app, uvicorn, OpenTelemetry |
| `app/state.py` | The one place that reads `app.state`, typed |
| `app/access.py` | The access check; not decorated, it holds the password |
| `app/target_client.py` | The call to the target |
| `app/rules/` | `response_rules.py` (load the two files), `response_check.py` (check an answer), `redacted_fields.py` (remove the named fields) |
| `app/routes/` | `target_routes.py` (`POST /`), `read_request.py`, `target_openapi.py` (its `/docs`), `health_routes.py` |
| `app/failures/` | `answers.py`, `body.py`, `exception_handlers.py`, `own_answers_check.py` |
| `app/logger/` | `decorators.py` (`log_debug`, `log_info`; sync functions only), `setup.py`, `formatters.py`, `quiet.py` |
| `run_local.py` | Local run, settings written in code (`manager` / `local-password`, port 8000, DEBUG) |
| `docker/`, `helm/` | The image (never holds the runtime files) and the OpenShift chart; see `docs/deployment.md` |
| `helm/files/*.json` | The two runtime files, one copy only: local run, tests and Helm |

## Mandatory coding rules (the owner enforces these strictly)

1. **Keyword-only everything**: every parameter after `*`, every call by keyword (`f(a=1)`), including library
   calls where possible. Only framework-fixed signatures stay positional (ASGI `__call__`, `logging.Filter.filter`,
   `Formatter.format`, middleware `__init__(app, ...)`, exception handlers). Tests and fixtures are exempt from the `*`.
2. **Type hints on everything**, including local variables (`x: int = ...`).
3. **Pydantic only** for data (no dataclasses). Models extend `FrozenModel`, config sections `BaseConfig`, the root
   `Settings` is the only `BaseSettings`.
4. **Logging by decorator**: every function gets `@log_debug` (all arguments in, result or error out). Key steps
   also get `@log_info(inputs=(...), outputs=(...))` (today: `load_schema`, `load_field_names`, `read_error_limits`,
   `check_own_answers`, `send_to_target`, `target_endpoint`). Write a log call by hand only when the message needs
   data from inside the function: the failure WARNING/ERROR of `logged_answer` and the DEBUG line
   of `check_body` with the original schema message. **Exceptions:**
   - functions whose arguments or result hold a password get no `@log_debug`: `check_access` (it receives only the
     access header value), `expected_credentials`, `call_target`, `response_in_time`, and `send_to_target` (it keeps its `@log_info` of
     method, URL and status). `TargetRequest.headers` has `repr=False`, so a `TargetRequest` passed on never logs
     them. `target_request_from` stays decorated on purpose: its arguments are the one DEBUG line with the target's
     `authorization` and the manager's access header (see the decisions);
   - helpers that run inside a recursion or a loop get no `@log_debug` when their one caller already logs the
     whole input and output (owner's decision 2026-11-17, measured: they repeated the body at every level, about 55
     times its size per request): `without_fields`,
     `every_error` (under `redacted_explanation`), `closest_answer`, `wrong_share`, `share_of` (under `check_body`);
   - also not decorated: `lifespan` (logging does not exist yet when it starts), `ManagerLoginDocumentation`
     (a library class), `read_body` (async: the decorators are sync only; its result is logged as an argument of
     `target_request_from`), `app/logger/`, `app/config/` (the logger imports it), exception constructors, and tests.
5. **Config or consts.** `app/config/`: what differs between environments, or is worth tuning, with a default.
   `app/consts.py`: the fixed contract (header names, status and error codes, logger names), one place, not
   configurable. A name or a value with one user sits at the top of that file.
6. **Empty `__init__.py`.** Every package has one and it stays empty. Every import names the module that defines
   the name; no re-exports, no `__all__`.
7. **Readable conditions**, as in redis-enterprise-services: `if x`, never `x is None`; `operator.is_not_none(x)` only
   where 0 or empty differs from None. The value comes first: `x.y if x else None`. Split a function near 20 lines.
8. **Simplicity over patterns.** Functions, not classes, unless a library requires a class. No speculative
   extension points, no protocols or interfaces with one implementation, no extra layers. One small file per
   concept; inherit where models share fields.
9. **Tools must pass**: `uv run ruff check .` and `uv run ruff format .` (line length 110),
   `uv run basedpyright` (strict, on `app`, `tests`, `docker`, `run_local.py`), `uv run lint-imports` (layers in
   `pyproject.toml`: `app`, and inside it `app.rules` and `app.config`; a new module needs a layer), `uv run pytest`. Pre-commit runs the first four.

## Decisions that look odd but are deliberate

Keep every one of these. Do not "fix" them without the owner.

- **Sync code + `requests`**: chosen for readability. FastAPI runs `def` routes in a thread pool. Only two things stay
  `async` because the libraries demand it: `lifespan` and `read_body` (Starlette reads the raw body only
  asynchronously; a `bytes` Body parameter would be JSON-parsed instead).
- **`verify=False`** to the targets: internal certificates. Do not "fix" it.
- **No `uv.lock` in git**: the lock stores every package's index URL, and the company network installs from a
  different Artifactory than pypi.org, so one lock cannot work in both. Each place resolves `pyproject.toml` against
  its own index; run `uv sync` once after cloning (pre-commit uses `uv run --frozen`).
- **Config** (owner's decision 2026-11-17): only the root `Settings` reads env and `.env`
  (`CLUSTER_CLIENT_<SECTION>__<FIELD>`); a section (`BaseConfig`) never reads env, so a flat name like
  `CLUSTER_CLIENT_URL` changes nothing, and `NoEnvFileSettings` really ignores `.env`. Defaults
  (`nested_model_default_partial_update`): the root gives every section a full default instance; a shape used several
  times (`HandlerSettings` → `FileSettings`) has no level or path of its own, and its
  parent gives a full instance. One env value (`CLUSTER_CLIENT_LOG__FILE__PATH`) keeps the other
  defaults. A section refuses unknown fields (`extra="forbid"`): a misspelled field stops the start; a name without a
  section is ignored.
- **Headers to the target: a prefix, not a list** (owner's decision 2026-11-16). The tool does not know which headers
  a target needs, and cannot tell the manager's headers from those added on the way (NGINX, DataPower and the
  OpenShift router add `x-forwarded-*`, `forwarded`, `host`, their own credentials). So the manager marks what goes
  to the target: every header that starts with `TARGET_PREFIX` (`x-target-`) is sent **without the prefix**;
  no other header reaches the target. The tool's own headers (`x-edge-method`, `x-edge-url`) are read, never sent.
  `authorization` to the target is optional (a metrics call may have none). A header exactly `x-target-` (no name), or
  naming a hop-by-hop or framing header (`REFUSED_TARGET_HEADERS`), is refused as `invalid_request`. The access
  header is never forwarded. OpenTelemetry sets `traceparent`.
- **`DOCUMENTED_TARGET_HEADERS`** stays: `/docs` needs it for "Try it out". Any other `x-target-*` header is sent too.
- **The method and the URL go as `requests` sends them** (owner's decision 2026-11-17: the manager also uses
  `requests`, so its behaviour is the standard): the method is any HTTP token and the URL any http(s) URL
  (`AnyHttpUrl`, no length limit); `TargetRequest` keeps both as received, and `requests` prepares them (method in
  upper case, URL quoted again). `requests`' own default headers, `trust_env` and userinfo handling are accepted.
- **`cluster` vs `target` in names**: code names that mean the target say `target` (`TargetRequest`,
  `send_to_target`, `target_status_code`, `x-edge-target-status`). Names that mean the service stay
  `cluster-client` (`ClusterClientError`, env prefix `CLUSTER_CLIENT_`, logger `cluster_client.failures`, realm,
  image, Helm).
- **Access** (owner's decision 2026-11-15): one header (`authorization`) with `Basic base64(username:password)`,
  scheme in any case, credentials compared in constant time, checked before the body is read. `/docs` shows it as
  an HTTP Basic login (documentation only). NGINX adds it, DataPower authenticates with it and passes it on; it is
  never sent to the target. Username and password have no defaults: the service does not start without them; in Helm
  they are required in `secret`. Health endpoints stay open (probes). More complex access logic only when the owner
  asks.
- **Response headers**: every target header is returned except `RECOMPUTED_RESPONSE_HEADERS` and any header that
  starts with `x-edge-`: `x-edge-error` means "cluster-client wrote this", so a target can never fake it. uvicorn's own
  `date` and `server` headers are off.
- **Redacted fields are names, not paths** (2026-12-30): a name in `redacted-fields.json` is removed at every depth. Paths
  needed about 60 lines and could not name a field under a map, such as `force_removed_instances.<site>`.
- **Failure file** (`logs/failures.log`, logger `cluster_client.failures`): one JSON line per failure with the whole
  error, the target's body without the redacted fields. A target body that cannot be decoded is written as it is
  (information before security, owner's decision 2026-11-17). DEBUG logs everything, on purpose.
- **The failure file always has the whole error, never cut** (owner's decision 2026-11-14): every failure the service
  answers itself (`invalid_request` and `internal_error` included) is written there with the full `reason` and
  `field`, at WARNING (ERROR for `internal_error`). Only the answer is cut. `internal_error` sends and logs the error
  and its traceback.
- **DEBUG logs the target password** in one place only: the arguments of `target_request_from`. The owner must always
  have one place with the full error and the whole call: the DEBUG file (`CLUSTER_CLIENT_LOG__LEVEL=DEBUG` and
  `CLUSTER_CLIENT_LOG__FILE__ENABLED=true`; off by default, the root level is INFO so no DEBUG line is built when no
  handler writes it). Never clean a secret without keeping it there.
- **Tracing** is OpenTelemetry, no metrics. Find a failure by the `trace_id` of `traceresponse` (the manager's own
  trace id). `LoggingInstrumentor` only adds `otelTraceID`/`otelSpanID` to records. The call to the target runs in a
  worker thread inside a copy of the request's context, so its span keeps the manager's trace. OTLP export is off by
  default.
- **Logs and traces to Elastic** (owner's decision 2026-11-15): the service never talks to Elastic. Helm
  `collector.enabled` adds an OpenTelemetry Collector as a native sidecar (an init container with
  `restartPolicy: Always`, so it stops after the service and sends its last lines): the service writes every line at `collector.logLevel`
  (default DEBUG, passwords included) as JSON to `app.log` (shared `emptyDir`) and sends spans to `127.0.0.1:4318`; the
  collector sends both to Elasticsearch with its own username and password, into `logs-cluster_client.otel-default`
  and `traces-cluster_client.otel-default` (the same in every network). Logs never leave through the service's OTLP
  (`enable_log_auto_instrumentation=False`). The file receiver is `file_log` (its type in collector-contrib 0.164.0;
  `filelog` is the deprecated alias); every component name was checked against 0.164.0. The collector keeps its read
  position in the `collector-state` `emptyDir`, so a restart resends nothing.
- **Quiet paths** (owner's decision 2026-11-15): requests to `QUIET_PATHS` (the two probes) write no line below
  WARNING in any handler, so their failures still reach the failure file, and get no span.
- `RequestsInstrumentor` patches `requests` in the whole process: a test client using `requests` in the same process
  gets its `traceparent` overwritten.
- **Timeouts** (owner's decision 2026-11-17): `forwarding.timeout_seconds` (28) covers the whole call, connect
  included; then the answer is `timeout` (the request may still run: "maybe done"). The worker thread keeps running
  after that (first suspect if hangs ever appear). `connect_timeout_seconds` (5) must be shorter; a connect timeout
  stays `connection_failed`. 28 is below the manager's own timeout (35 seconds).
- **Errors raised before sending** (any `requests` error that is a `ValueError`) are `invalid_request`: surely not
  sent, and a bug on the manager's side, so no retry.
- The long `reason` text of `requests` errors is kept as is.
- **One refusal at a time**: a model error is reported before a refused header.
- **`/health/ready` answers `up` and checks nothing more** (owner's decision 2026-11-18): uvicorn serves requests
  only after `lifespan` finished, so the schema and field file are loaded and checked; a failed start exits. A
  neutral tool holds no list of targets to check.
- **404 and 405 are not described in `/docs`** (owner's decision 2026-11-17); the general rule (`x-edge-error` on every
  own answer) is in the docs pages.
- **The firewall schema is checked by the draft it declares** (`validator_for`): draft-04 today, the firewall's
  draft, on purpose. Tests use the same real files in `helm/files/` (no copy). The regex engine (Python's, not
  ECMA's) stays until IT answers. JSON that we accept and DataPower might not (duplicate keys, odd UTF-8) is a known,
  accepted gap.
- **Firewall faithfulness**: the firewall accepts only standard JSON, so `NaN`/`Infinity` are rejected as
  `not_json`. A body too deep for Python is rejected (`too_deep`), never a 500. Non-JSON answers stay rejected.
- **Every body the service writes passes the firewall schema** (`helm/files/response-schema.json`: one object per
  Redis Enterprise route for RS 8.2.0-25 and 8.2.6-58.26, plus `error_response` and `relay_error` for this service's
  own error body; built by `tools/build_response_schema.py` in `redis-enterprise-lab/re-map`, notes in
  `schemas/firewall/RESPONSE-NOTES.md` there; strings are at most 256 unless a regex allows more). The limits are **read from the
  schema at startup** (`definitions.relay_error`; owner's decisions 2026-11-16 and 2026-11-17), never configured. A
  missing limit stops the start. Above `max_parts`, the last part
  says how many characters were not sent; a longer `field` is cut from the start, `...` included. `check_own_answers`
  checks every rule keyword of the draft (owner's decision: stays).
- **The rejection `reason`** (owner's decision 2026-11-13, because of DataPower's character limit): only the
  `redacted_fields` are removed, from a copy of the body; everything else, even an unknown password, goes out in full
  (information first). `rule` and `field` always come from the real failure; `reason` from the copy's failure at the
  same path, else `redacted_reason`. The original message stays in the DEBUG log. `redacted_explanation` looks at every
  failure of the copy, `anyOf` context included. No generic fallback: no `except Exception` around building the
  explanation.
- **The runtime files live only in `helm/files/`** (owner's decision 2026-11-15: never two copies). Helm reads only
  inside the chart, so the local default paths point there too. In Helm each file is mounted at its own path
  (`files.*`, `subPath`) and the chart passes the paths, the port and the log paths as env (owner's decision
  2026-11-17); `values.schema.json` forbids those keys in `config`/`secret`. The Dockerfile's env stays the default
  for a run without Helm.
- **One schema, one redacted-fields file per service.** For another technology, first change the schema; change the
  logic only if there is no other choice. Redis-specific defaults stay.
- **No field is removed from an answer** (owner's decision 2026-12-30): the schema is exact, so an answer passes with
  every field or is rejected. `ignored-fields.json` is gone.
- Rejected simplifications (owner, 2026-11-17): merging `expected_credentials` into `check_access`, merging the three
  exception handlers, splitting `failed_request_answer`.

## Tests

- **Unit tests only, on the main logic.** No integration or E2E tests, no tests of code that only connects parts, no
  coverage gate. One assertion and one behaviour per test.
- **Test only this project's logic. Never test library behaviour** (Pydantic validation, env parsing, logging
  propagation, SecretStr masking...). Ask: "if this fails, is the bug in our code?" If not, do not write it.
- The target is faked by replacing `app.target_client.requests.request` (`tests/support/fake_target_api.py`, the
  `fake_target` fixture in `tests/conftest.py`).
- The schema and the redacted fields are the real ones in `helm/files/` (`tests/support/rules.py`, `RULES`); small test
  schemas go through `rules_of` there.
- `tests/support/cluster_samples/`: 43 real Redis Enterprise answers, passwords replaced; `tests/unit/rules/test_samples.py`
  runs every one through the real files.
- Layout: `tests/unit/` mirrors `app/`; one file per module or concept. 215 tests today.
- Run: `uv run pytest`.

## Diagrams and docs

- `docs/diagrams/`: `context`, `happy-path` (the call that works, failures as stubs; read it first), `flow`, `sequence`, `class-diagram` (modules), `startup`, `deployment`. Each is a
  `.drawio` and a `.drawio.png` exported from it (`drawio -x -f png -e -b 20 -o <name>.drawio.png <name>.drawio`).
- When a code change makes a diagram or a page in `docs/` wrong, update it in the same task (edit the cells in place,
  keep the layout, export the PNG again and look at it). Do not touch diagrams for changes they do not show.
- `docs/proposals/` is history; do not update it.
- `README.md` holds installation and usage only, no code explanations.

## Working with the owner

- The owner writes in Hebrew. Keep answers short.
- A question ("why...?", "what is...?") is **not** a request to change code. Answer, propose, wait for "yes".
- Several decisions: ask one plain question per message.
- **Never commit** unless explicitly asked. Conventional Commits.
- Do not invent facts; what is an owner's decision, ask.

## Open items (do not implement without the owner)

- A header sent twice (two `x-target-*` with the same name) reaches the target with its first value only
  (`dict(request.headers)`). The same holds for the answer: `returned_headers` builds a `dict[str, str]`, so a header
  the target sends several times (e.g. `Set-Cookie`) reaches the manager as one comma-joined value. To check: how
  complicated it is to keep every value, in both directions.
- `GET /v1/cluster/certificates` is rejected: the schema allows 256 characters for the private keys (`api_key`, ...),
  a real one has about 3,300. Decide: fix the schema in the lab and with IT, or keep the route blocked.
- `check_own_answers` tests only the largest error body. A schema that requires `rule`, or puts a `pattern` on
  `reason[*]` or `field`, can pass the startup check and still block a smaller or more varied own answer. Waiting for
  a separate PR.
