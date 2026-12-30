# Configuration

## How a setting is named and found

- Every setting is a field of a class in `app/config/`. The root class is `Settings` in `app/config/settings.py`; each
  section is a class there (`LoggingSettings` is in `logging.py`).
- `Settings` reads environment variables, and a `.env` file in the working directory, named
  `CLUSTER_CLIENT_<SECTION>__<FIELD>`: upper case, `__` between levels.
  - `ForwardingSettings.timeout_seconds` → `CLUSTER_CLIENT_FORWARDING__TIMEOUT_SECONDS`
  - `LoggingSettings.console.level` → `CLUSTER_CLIENT_LOG__CONSOLE__LEVEL`
- An environment variable wins over `.env`. One value changes one field; the other fields keep their defaults.
- Only what differs between environments, or is worth tuning, is a setting. The fixed contract (header names, error
  codes, status codes, texts) is in `app/consts.py` and cannot be changed from outside.
- A misspelled field inside a known section (`CLUSTER_CLIENT_FORWARDING__TIMEOUT_SECOND`) stops the start. A name
  without a known section (`CLUSTER_CLIENT_FOO`) is ignored.
- Every value is checked when the service starts. A wrong value stops it with the field's name.
- `run_local.py` does not read the environment or `.env`: its settings are written in the file (`NoEnvFileSettings`).
- The container image sets `SERVER__HOST`, `SERVER__PORT`, the two `VALIDATION__*_PATH` and the two `LOG__*__PATH`
  (`docker/Dockerfile`). The Helm chart sets the port and the four paths again from its values
  (see [deployment.md](deployment.md)).

The only required settings are `CLUSTER_CLIENT_ACCESS__USERNAME` and `CLUSTER_CLIENT_ACCESS__PASSWORD`.

## Every setting

The names below leave out the `CLUSTER_CLIENT_` prefix.

### `SERVER__*` (`app/config/settings.py`)

| Field | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | Address uvicorn listens on (`0.0.0.0` in the image) |
| `PORT` | `8000` | Port, 1 to 65535 |

### `ACCESS__*` (`app/config/settings.py`)

| Field | Default | Meaning |
|---|---|---|
| `USERNAME` | required | The manager's user. No `:` |
| `PASSWORD` | required | The manager's password. Keep it in a Secret, never in a file in git |

### `VALIDATION__*` (`app/config/settings.py`)

| Field | Default | Meaning |
|---|---|---|
| `SCHEMA_PATH` | `helm/files/response-schema.json` | The firewall's JSON Schema. In the image: `/etc/cluster-client/response-schema.json` |
| `REDACTED_FIELDS_PATH` | `helm/files/redacted-fields.json` | Field paths left out of a rejection's `reason` and of the failure file |

The two files are read once, at startup. A field path looks like `$.a.b` or `$[*].a` (`[*]` is every item of a
list). An index like `[0]`, or a path that ends in `[*]`, stops the start.

### `FORWARDING__*` (`app/config/settings.py`)

| Field | Default | Meaning |
|---|---|---|
| `CONNECT_TIMEOUT_SECONDS` | `5.0` | Connect timeout. A connect timeout is `connection_failed` (not sent) |
| `TIMEOUT_SECONDS` | `28.0` | The whole call to the target, connect included. Must be longer than the connect timeout. Keep it below the manager's own timeout (35 s) |

### `LOG__*` (`app/config/logging.py`)

| Field | Default | Meaning |
|---|---|---|
| `LEVEL` | `INFO` | The lowest level any handler can write. Set `DEBUG` to get DEBUG lines anywhere |
| `CONSOLE__ENABLED`, `__LEVEL`, `__FORMAT` | `true`, `INFO`, `line` | Terminal (stdout). Format `line` or `json` |
| `FILE__ENABLED`, `__LEVEL`, `__FORMAT` | `false`, `DEBUG`, `json` | Main file |
| `FILE__PATH`, `__MAX_BYTES`, `__BACKUP_COUNT` | `logs/app.log`, `10485760`, `5` | Rotated at 10 MiB, 5 old files kept |
| `FAILURE_FILE__ENABLED`, `__LEVEL`, `__FORMAT` | `true`, `WARNING`, `json` | One line per failure |
| `FAILURE_FILE__PATH`, `__MAX_BYTES`, `__BACKUP_COUNT` | `logs/failures.log`, `10485760`, `5` | |

The DEBUG file holds everything, the target's password included, on purpose. To turn it on:
`CLUSTER_CLIENT_LOG__LEVEL=DEBUG` and `CLUSTER_CLIENT_LOG__FILE__ENABLED=true`.

### `TELEMETRY__*` (`app/config/settings.py`)

| Field | Default | Meaning |
|---|---|---|
| `EXPORT_ENABLED` | `false` | Send spans over OTLP/HTTP |
| `OTLP_ENDPOINT` | `http://localhost:4318` | An http or https URL, no query, no trailing `/`; `/v1/traces` is added |
