import hmac
import json
import os
import time
import uuid
import urllib.error
import urllib.request
import socket
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

BITNET_URL = os.getenv("BITNET_URL", "http://127.0.0.1:8092").rstrip("/")
REQUEST_TIMEOUT = int(os.getenv("BITNET_TIMEOUT", "600"))

SECRET_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "BitNetApiAdapter"
TOKEN_FILE = SECRET_DIR / "service-token"

try:
    API_TOKEN = TOKEN_FILE.read_text(encoding="utf-8").strip()
except OSError as exc:
    raise RuntimeError(f"Cannot read API token file: {TOKEN_FILE}") from exc

if len(API_TOKEN) != 64 or any(c not in "0123456789abcdef" for c in API_TOKEN):
    raise RuntimeError("API token file must contain exactly 64 lowercase hexadecimal characters.")

JSON_GRAMMAR = r'''
root ::= object
object ::= "{" ws "}" | "{" ws pair (ws "," ws pair)* ws "}"
pair ::= string ws ":" ws value
value ::= object | array | string | number | boolean | null
array ::= "[" ws "]" | "[" ws value (ws "," ws value)* ws "]"
string ::= "\"" char* "\""
char ::= [^"\\\x7F\x00-\x1F] | "\\" (["\\/bfnrt] | "u" [0-9a-fA-F]{4})
number ::= "-"? ("0" | [1-9] [0-9]*) ("." [0-9]+)? ([eE] [+-]? [0-9]+)?
boolean ::= "true" | "false"
null ::= "null"
ws ::= [ \t\n]*
'''

app = FastAPI(
    title="BitNet OpenAI-Compatible API",
    version="0.3.0",
    description="Authenticated local API adapter for BitNet CPU inference.",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def require_api_token(authorization: str | None):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    scheme, separator, supplied_token = authorization.partition(" ")

    if (
        not separator
        or scheme.lower() != "bearer"
        or not hmac.compare_digest(supplied_token, API_TOKEN)
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def upstream_get(path: str):
    request = urllib.request.Request(
        f"{BITNET_URL}{path}",
        headers={"Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def upstream_post(path: str, payload: dict):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{BITNET_URL}{path}",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, {
            "error": {
                "message": "BitNet inference server rejected the request.",
                "type": "upstream_error",
                "code": "upstream_http_error",
            }
        }
    except (TimeoutError, socket.timeout):
        return 504, {
            "error": {
                "message": "BitNet inference request timed out.",
                "type": "upstream_error",
                "code": "upstream_timeout",
            }
        }
    except (urllib.error.URLError, ConnectionError, OSError):
        return 502, {
            "error": {
                "message": "BitNet inference server is unavailable.",
                "type": "upstream_error",
                "code": "upstream_connection_error",
            }
        }


def build_json_prompt(messages: list) -> str:
    parts = []
    system_instructions = []
    last_role = None

    for message in messages:
        if not isinstance(message, dict):
            raise HTTPException(status_code=400, detail="Each message must be an object.")

        role = message.get("role")
        content = message.get("content")

        if not isinstance(content, str):
            raise HTTPException(
                status_code=400,
                detail="JSON mode currently supports string message content only.",
            )

        if role in ("system", "developer"):
            system_instructions.append(content)

        elif role == "user":
            if system_instructions:
                content = (
                    "System instructions:\n"
                    + "\n".join(system_instructions)
                    + "\n\n"
                    + content
                )
                system_instructions.clear()

            parts.append(f"User: {content}<|eot_id|>Assistant:")
            last_role = "user"

        elif role == "assistant":
            parts.append(f"{content}<|eot_id|>")
            last_role = "assistant"

        else:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported message role in JSON mode: {role}",
            )

    if system_instructions:
        raise HTTPException(
            status_code=400,
            detail="System/developer instructions must be followed by a user message.",
        )

    if last_role != "user":
        raise HTTPException(
            status_code=400,
            detail="JSON-mode conversations must end with a user message.",
        )

    return "".join(parts)


def validate_request_limits(payload: dict, messages: list):
    if len(messages) > 32:
        raise HTTPException(
            status_code=400,
            detail="A maximum of 32 messages is allowed.",
        )

    total_chars = 0

    for index, message in enumerate(messages):
        content = message["content"]

        if len(content) > 4096:
            raise HTTPException(
                status_code=400,
                detail=f"Message {index} exceeds the 4096-character limit.",
            )

        total_chars += len(content)

    if total_chars > 8192:
        raise HTTPException(
            status_code=400,
            detail="Total message content exceeds the 8192-character limit.",
        )

    if "max_tokens" in payload and "max_completion_tokens" in payload:
        raise HTTPException(
            status_code=400,
            detail="Specify only one of max_tokens or max_completion_tokens.",
        )

    token_field = (
        "max_completion_tokens"
        if "max_completion_tokens" in payload
        else "max_tokens"
    )

    if token_field in payload:
        value = payload[token_field]

        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 1 <= value <= 2048
        ):
            raise HTTPException(
                status_code=400,
                detail=f"{token_field} must be an integer between 1 and 2048.",
            )

def json_mode_completion(payload: dict):
    messages = payload["messages"]
    prompt = build_json_prompt(messages)

    max_tokens = payload.get(
        "max_completion_tokens",
        payload.get("max_tokens", 256),
    )

    if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 2048:
        raise HTTPException(
            status_code=400,
            detail="max_tokens must be an integer between 1 and 2048.",
        )

    temperature = payload.get("temperature", 0)

    if (
        isinstance(temperature, bool)
        or not isinstance(temperature, (int, float))
        or not 0 <= temperature <= 2
    ):
        raise HTTPException(status_code=400, detail="temperature must be between 0 and 2.")

    upstream_payload = {
        "prompt": prompt,
        "n_predict": max_tokens,
        "temperature": temperature,
        "grammar": JSON_GRAMMAR,
    }

    if "top_p" in payload:
        top_p = payload["top_p"]
        if isinstance(top_p, bool) or not isinstance(top_p, (int, float)) or not 0 < top_p <= 1:
            raise HTTPException(status_code=400, detail="top_p must be greater than 0 and at most 1.")
        upstream_payload["top_p"] = top_p

    if "top_k" in payload:
        top_k = payload["top_k"]
        if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < 1:
            raise HTTPException(status_code=400, detail="top_k must be a positive integer.")
        upstream_payload["top_k"] = top_k

    if "seed" in payload:
        seed = payload["seed"]
        if isinstance(seed, bool) or not isinstance(seed, int):
            raise HTTPException(status_code=400, detail="seed must be an integer.")
        upstream_payload["seed"] = seed

    if "stop" in payload:
        stop = payload["stop"]
        if isinstance(stop, str):
            upstream_payload["stop"] = [stop]
        elif isinstance(stop, list) and all(isinstance(item, str) for item in stop):
            upstream_payload["stop"] = stop
        else:
            raise HTTPException(status_code=400, detail="stop must be a string or an array of strings.")

    status, result = upstream_post("/completion", upstream_payload)

    if status != 200:
        return JSONResponse(status_code=status, content=result)

    if not isinstance(result, dict) or not isinstance(result.get("content"), str):
        raise HTTPException(
            status_code=502,
            detail="BitNet returned an invalid JSON-mode completion response.",
        )

    content = result["content"]

    try:
        parsed_content = json.loads(content)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=502,
            detail="BitNet returned content that was not valid JSON.",
        ) from exc

    if not isinstance(parsed_content, dict):
        raise HTTPException(
            status_code=502,
            detail="BitNet JSON-mode output was not a JSON object.",
        )

    prompt_tokens = int(result.get("tokens_evaluated", 0))
    completion_tokens = int(result.get("tokens_predicted", 0))

    response = {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": "bitnet",
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": "stop" if result.get("stop") else "length",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }

    return JSONResponse(status_code=200, content=response)


@app.get("/")
def root():
    return {
        "name": "BitNet API Adapter",
        "version": app.version,
        "upstream": BITNET_URL,
        "documentation": "disabled",
        "authentication": "Bearer token required for /v1 endpoints",
    }


@app.get("/health")
def health():
    try:
        upstream = upstream_get("/health")
        return {"status": "ok", "adapter": "ok", "bitnet": upstream}
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="BitNet upstream is unhealthy.",
        ) from None


@app.get("/v1/models")
def list_models(authorization: str | None = Header(default=None)):
    require_api_token(authorization)

    return {
        "object": "list",
        "data": [
            {
                "id": "bitnet",
                "object": "model",
                "created": int(time.time()),
                "owned_by": "local",
            }
        ],
    }


@app.post("/v1/chat/completions")
def chat_completions(
    payload: dict,
    authorization: str | None = Header(default=None),
):
    require_api_token(authorization)

    messages = payload.get("messages")
    if not isinstance(messages, list) or not messages:
        raise HTTPException(
            status_code=400,
            detail="'messages' must be a non-empty array.",
        )

    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise HTTPException(
                status_code=400,
                detail=f"Message {index} must be an object.",
            )

        role = message.get("role")
        response_format = payload.get("response_format")
        json_mode = (
            isinstance(response_format, dict)
            and response_format.get("type") == "json_object"
        )

        allowed_roles = (
            ("user", "assistant", "system", "developer")
            if json_mode
            else ("user", "assistant")
        )

        if role not in allowed_roles:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported message role: {role}.",
            )

        if not isinstance(message.get("content"), str):
            raise HTTPException(
                status_code=400,
                detail=f"Message {index} content must be a string.",
            )

    validate_request_limits(payload, messages)

    if payload.get("stream", False):
        raise HTTPException(
            status_code=501,
            detail="Streaming is not supported by adapter version 0.3.0.",
        )

    response_format = payload.get("response_format")

    if isinstance(response_format, dict):
        format_type = response_format.get("type")

        if format_type == "json_object":
            return json_mode_completion(payload)

        if format_type == "json_schema":
            raise HTTPException(
                status_code=501,
                detail="JSON Schema enforcement is not supported yet. Use json_object mode.",
            )

        if format_type not in (None, "text"):
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported response_format type: {format_type}",
            )

    upstream_payload = dict(payload)
    upstream_payload["model"] = "bitnet"

    if "max_completion_tokens" in upstream_payload:
        upstream_payload["max_tokens"] = upstream_payload.pop(
            "max_completion_tokens"
        )

    status, result = upstream_post("/v1/chat/completions", upstream_payload)

    if isinstance(result, dict) and result.get("object") == "chat.completion":
        result["model"] = "bitnet"

    return JSONResponse(status_code=status, content=result)
