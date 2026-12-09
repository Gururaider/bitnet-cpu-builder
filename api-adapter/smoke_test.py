import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "http://127.0.0.1:8093"
TOKEN_FILE = (
    Path(os.getenv("LOCALAPPDATA", str(Path.home())))
    / "BitNetApiAdapter"
    / "service-token"
)

TOKEN = TOKEN_FILE.read_text(encoding="utf-8").strip()
HEADERS = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json",
    "Accept": "application/json",
}


def request(path, payload=None, authenticated=True):
    headers = dict(HEADERS) if authenticated else {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        headers=headers,
        method="POST" if payload is not None else "GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            detail = json.loads(body)
        except json.JSONDecodeError:
            detail = body
        return exc.code, detail


def check(name, condition, detail=""):
    print(f"{'PASS' if condition else 'FAIL'}: {name}")
    if detail:
        print(f"      {detail}")
    if not condition:
        raise SystemExit(1)


print("BitNet API Adapter OpenAI-compatible smoke test")
print("=" * 52)

status, result = request("/v1/models")
check(
    "Authenticated model listing",
    status == 200 and any(m.get("id") == "bitnet" for m in result.get("data", [])),
    f"HTTP {status}",
)

status, _ = request("/v1/models", authenticated=False)
check("Unauthenticated request rejected", status == 401, f"HTTP {status}")

chat_payload = {
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "What is 2 + 2? Answer with only the number."}
    ],
    "max_tokens": 30,
    "temperature": 0,
}

status, result = request("/v1/chat/completions", chat_payload)
valid_chat = (
    status == 200
    and result.get("object") == "chat.completion"
    and result.get("model") == "bitnet"
    and isinstance(result.get("choices"), list)
    and len(result["choices"]) > 0
    and result["choices"][0].get("message", {}).get("role") == "assistant"
    and isinstance(result.get("usage"), dict)
)
check("Standard chat completion structure", valid_chat, f"HTTP {status}")

if valid_chat:
    print("      Content:", result["choices"][0]["message"].get("content"))
    print("      Usage:", result["usage"])

json_payload = {
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "Return a JSON object with answer equal to 4."}
    ],
    "response_format": {"type": "json_object"},
    "max_tokens": 100,
    "temperature": 0,
}

status, result = request("/v1/chat/completions", json_payload)

json_content = None
json_valid = False
if status == 200:
    try:
        json_content = result["choices"][0]["message"]["content"]
        parsed = json.loads(json_content)
        json_valid = (
            result.get("object") == "chat.completion"
            and result.get("model") == "bitnet"
            and isinstance(parsed, dict)
            and "answer" in parsed
        )
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        json_valid = False

check("JSON-mode OpenAI-compatible response", json_valid, f"HTTP {status}")
if json_valid:
    print("      Content:", json_content)

print("=" * 52)
print("All smoke tests passed.")
