import json
import os
import urllib.error
import urllib.request
from pathlib import Path

base_url = "http://127.0.0.1:8093"
token_file = (
    Path(os.getenv("LOCALAPPDATA", str(Path.home())))
    / "BitNetApiAdapter"
    / "service-token"
)
token = token_file.read_text(encoding="utf-8").strip()

def post(payload):
    request = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))

def report(name, status, result, expected):
    actual = None
    if status == 200:
        choices = result.get("choices", [])
        if choices:
            actual = choices[0].get("finish_reason")

    passed = status == 200 and actual == expected
    print(f"{'PASS' if passed else 'FAIL'}: {name}")
    print(f"      HTTP {status}; finish_reason={actual}; expected={expected}")
    if not passed:
        print(f"      Response: {result}")
    return passed

print("BitNet finish-reason tests")
print("=" * 40)

limited_status, limited_result = post({
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "Explain what a CPU does."}
    ],
    "max_tokens": 1,
    "temperature": 0,
})

natural_status, natural_result = post({
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "What is 2 + 2? Answer with only the number."}
    ],
    "max_tokens": 30,
    "temperature": 0,
})

limited_ok = report(
    "Token-limited response",
    limited_status,
    limited_result,
    "length",
)

natural_ok = report(
    "Naturally completed response",
    natural_status,
    natural_result,
    "stop",
)

print("=" * 40)
if limited_ok and natural_ok:
    print("Both finish-reason tests passed.")
else:
    raise SystemExit(1)
