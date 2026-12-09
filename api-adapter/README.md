# BitNet API Adapter

Version: **0.3.0**

A standalone Windows-hosted HTTP adapter that exposes a limited OpenAI-compatible API for a separate BitNet CPU inference server.

The adapter uses FastAPI and Uvicorn. It communicates with BitNet through its HTTP API using Python's standard library.

## Architecture

```text
OpenAI-compatible client
          |
          | HTTP + Bearer token
          v
127.0.0.1:8093
BitNet API Adapter
          |
          | HTTP
          v
127.0.0.1:8092
BitNet CPU inference container
```

The adapter and inference backend are separate processes. The adapter does not modify the backend container.

This project is independent of FreeLLMAPI, LiteLLM, ComfyUI and NCNN.

## Requirements

- Windows with PowerShell.
- Python 3.10 or newer.
- Runtime dependencies installed from `requirements.txt`.
- A running BitNet inference server exposing `/health`, `/completion` and `/v1/chat/completions`.
- A valid bearer token in the configured token file.

Install the runtime dependencies in a virtual environment:

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

If the `py` launcher is unavailable, create the environment with your installed Python executable instead. Configure `BITNET_PYTHON` to point to the environment's `python.exe` before running the startup script.

The dependency file pins FastAPI and Uvicorn. The adapter uses Python's standard library for upstream HTTP requests; no additional HTTP client package is required at runtime.

The startup script uses the interpreter configured by the `BITNET_PYTHON` environment variable. If it is unset, the script uses `python` from `PATH`.

The current backend and adapter addresses are:

| Service | Address |
|---|---|
| BitNet backend | `http://127.0.0.1:8092` |
| API adapter | `http://127.0.0.1:8093` |

## Authentication

The `/v1` endpoints require:

```http
Authorization: Bearer YOUR_SERVICE_TOKEN
```

The token is stored outside this project directory:

`%LOCALAPPDATA%\BitNetApiAdapter\service-token`

The token must not be committed to source control, included in logs, or shared with clients.

The root and health endpoints do not require authentication.

## Start and stop

Run these commands from this directory.

Start:

```powershell
.\start.ps1
```

The startup script:
1. Checks the BitNet backend health.
2. Reuses an already healthy adapter.
3. Checks whether port 8093 is occupied.
4. Starts Uvicorn bound to `127.0.0.1`.
5. Waits for the adapter health check.

Stop:

```powershell
.\stop.ps1
```

The shutdown script verifies the listener process before stopping it. It does not stop BitNet inference.

## API endpoints

| Method | Endpoint | Authentication |
|---|---|---|
| GET | `/` | None |
| GET | `/health` | None |
| GET | `/v1/models` | Bearer token |
| POST | `/v1/chat/completions` | Bearer token |

Automatic API documentation endpoints are disabled.

## Example request

```http
POST /v1/chat/completions
Host: 127.0.0.1:8093
Authorization: Bearer YOUR_SERVICE_TOKEN
Content-Type: application/json
```

```json
{
  "model": "bitnet",
  "messages": [
    {
      "role": "user",
      "content": "What is 2 + 2? Answer with only the number."
    }
  ],
  "max_completion_tokens": 64
}
```

## Request limits

- Maximum 32 messages.
- Maximum 4,096 characters per message.
- Maximum 8,192 characters across all message content.
- Output token limit: 1 to 2,048.
- Specify only one of `max_tokens` and `max_completion_tokens`.

## JSON mode

The adapter supports:

```json
{
  "response_format": {
    "type": "json_object"
  }
}
```

JSON mode uses grammar-constrained generation through the backend `/completion` endpoint. The adapter checks that the generated content parses as a JSON object.

JSON Schema enforcement is not supported.

## Error handling

The adapter maps upstream connection failures to HTTP 502 and timeouts to HTTP 504. Upstream HTTP error status codes are preserved, with a sanitized error response.

Local request validation errors use HTTP 400. Authentication failures use HTTP 401.

See [API-COMPATIBILITY.md](API-COMPATIBILITY.md) for the tested behavior and limitations.

## Regression tests

The following scripts are included:

| Test script | Purpose |
|---|---|
| `smoke_test.py` | Authentication, model listing, standard chat and JSON mode |
| `valid_request_limits_test.py` | Valid requests using `max_completion_tokens` |
| `request_limits_test.py` | Invalid request and token limits |
| `message_validation_test.py` | Message structure and content validation |
| `role_compatibility_test.py` | Supported message roles |
| `finish_reason_test.py` | Stop and length finish reasons |
| `upstream_error_test.py` | Upstream error behavior |

Run the main regression tests with the configured Python interpreter:

```powershell
$Python = if ($env:BITNET_PYTHON) {
    $env:BITNET_PYTHON
} else {
    (Get-Command python -ErrorAction Stop).Source
}

& $Python .\smoke_test.py
& $Python .\valid_request_limits_test.py
& $Python .\request_limits_test.py
```

## Security boundaries

- The adapter binds to loopback only.
- Bearer-token authentication protects `/v1` endpoints.
- The token is stored outside this project directory.
- FastAPI interactive documentation and OpenAPI endpoints are disabled.
- The adapter does not expose a public network listener.
- The adapter does not manage or restart the BitNet inference container.

This is a local experimental service, not a hardened public-facing API gateway. Do not expose it directly to an untrusted network.

## Known limitations

- No streaming.
- No JSON Schema enforcement.
- No tool or function calling.
- No multimodal input or output.
- Only string message content is accepted.
- Model accuracy is inconsistent on complex technical and coding tasks.

The adapter's basic API compatibility tests do not establish full compatibility with every OpenAI API client or feature.


