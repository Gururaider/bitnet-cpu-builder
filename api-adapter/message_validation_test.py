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

tests = [
    ("Unsupported role", [{"role": "unsupported_role", "content": "Test"}]),
    ("System role", [{"role": "system", "content": "Test"}]),
    ("Non-string content", [{"role": "user", "content": {"text": "Test"}}]),
    ("Non-object message", ["invalid message"]),
]

print("Adapter message-validation tests")
print("=" * 42)

for name, messages in tests:
    payload = {"model": "bitnet", "messages": messages, "max_tokens": 10}
    req = urllib.request.Request(
        base_url + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            status = response.status
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        status = exc.code
        result = json.loads(exc.read().decode("utf-8"))

    passed = status == 400
    print(f"{'PASS' if passed else 'FAIL'}: {name} — HTTP {status}")
    if not passed:
        print("      Response:", result)
        raise SystemExit(1)

print("=" * 42)
print("All validation tests passed.")
