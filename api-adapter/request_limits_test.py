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

headers = {
    "Authorization": f"Bearer {token}",
    "Content-Type": "application/json",
}

def post(payload):
    req = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code

def messages_with_count(count):
    return [
        {"role": "user", "content": "x"}
        for _ in range(count)
    ]

tests = [
    ("Too many messages", {
        "messages": messages_with_count(33)
    }),
    ("Message exceeds 4096 characters", {
        "messages": [{"role": "user", "content": "x" * 4097}]
    }),
    ("Total content exceeds 8192 characters", {
        "messages": [
            {"role": "user", "content": "x" * 4096},
            {"role": "assistant", "content": "x" * 4096},
            {"role": "user", "content": "x"}
        ]
    }),
    ("Zero output tokens", {
        "messages": [{"role": "user", "content": "Test"}],
        "max_tokens": 0
    }),
    ("Output tokens above 2048", {
        "messages": [{"role": "user", "content": "Test"}],
        "max_tokens": 2049
    }),
    ("Conflicting token fields", {
        "messages": [{"role": "user", "content": "Test"}],
        "max_tokens": 100,
        "max_completion_tokens": 100
    }),
]

print("Request-limit validation tests")
print("=" * 48)

for name, extra in tests:
    payload = {"model": "bitnet", **extra}
    status = post(payload)
    passed = status == 400
    print(f"{'PASS' if passed else 'FAIL'}: {name} — HTTP {status}")
    if not passed:
        raise SystemExit(1)

print("=" * 48)
print("All six invalid-request tests passed.")
