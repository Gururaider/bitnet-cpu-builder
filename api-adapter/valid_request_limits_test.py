import json
import os
import urllib.error
import urllib.request
from pathlib import Path

base_url = "http://127.0.0.1:8093"
token = (
    Path(os.getenv("LOCALAPPDATA", str(Path.home())))
    / "BitNetApiAdapter"
    / "service-token"
).read_text(encoding="utf-8").strip()

def post(payload):
    req = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"detail": body}

print("Valid request compatibility tests")
print("=" * 46)

status, result = post({
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "What is 2 + 2? Answer with only the number."}
    ],
    "max_completion_tokens": 10,
    "temperature": 0,
})

standard_ok = (
    status == 200
    and result.get("object") == "chat.completion"
    and result.get("model") == "bitnet"
    and isinstance(result.get("choices"), list)
    and len(result["choices"]) > 0
    and isinstance(result["choices"][0].get("message", {}).get("content"), str)
    and result["usage"].get("completion_tokens", 999) <= 10
)

print(f"{'PASS' if standard_ok else 'FAIL'}: Standard max_completion_tokens — HTTP {status}")
if standard_ok:
    print("      Content:", result["choices"][0]["message"]["content"])
    print("      Completion tokens:", result["usage"]["completion_tokens"])
else:
    print("      Response:", result)
    raise SystemExit(1)

status, result = post({
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "Return a JSON object with answer equal to 4."}
    ],
    "response_format": {"type": "json_object"},
    "max_completion_tokens": 100,
    "temperature": 0,
})

json_ok = False
if status == 200:
    try:
        content = result["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        json_ok = (
            result.get("object") == "chat.completion"
            and result.get("model") == "bitnet"
            and isinstance(parsed, dict)
            and "answer" in parsed
        )
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        pass

print(f"{'PASS' if json_ok else 'FAIL'}: JSON-mode max_completion_tokens — HTTP {status}")
if json_ok:
    print("      Parsed JSON:", parsed)
else:
    print("      Response:", result)
    raise SystemExit(1)

print("=" * 46)
print("Both valid-request tests passed.")
