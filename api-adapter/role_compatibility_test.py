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

print("JSON and standard-role compatibility tests")
print("=" * 48)

status, result = post({
    "model": "bitnet",
    "messages": [
        {"role": "system", "content": "Always return the requested answer as JSON."},
        {"role": "user", "content": "Return an object with answer equal to 4."}
    ],
    "response_format": {"type": "json_object"},
    "max_tokens": 100,
    "temperature": 0,
})

json_pass = False
if status == 200:
    try:
        content = result["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        json_pass = isinstance(parsed, dict) and "answer" in parsed
    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        pass

print(f"{'PASS' if json_pass else 'FAIL'}: System role accepted in JSON mode — HTTP {status}")
if not json_pass:
    print("      Response:", result)
    raise SystemExit(1)

status, result = post({
    "model": "bitnet",
    "messages": [
        {"role": "system", "content": "Test standard-mode rejection."},
        {"role": "user", "content": "Say hello."}
    ],
    "max_tokens": 10,
})

text_pass = status == 400
print(f"{'PASS' if text_pass else 'FAIL'}: System role rejected in standard mode — HTTP {status}")
if not text_pass:
    print("      Response:", result)
    raise SystemExit(1)

print("=" * 48)
print("Both role-compatibility tests passed.")
