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

payload = {
    "model": "bitnet",
    "messages": [
        {"role": "user", "content": "Say hello."}
    ],
    "max_tokens": 10,
    "temperature": 0,
    "top_p": -1
}

req = urllib.request.Request(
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
    with urllib.request.urlopen(req, timeout=60) as response:
        status = response.status
        body = response.read().decode("utf-8")
except urllib.error.HTTPError as exc:
    status = exc.code
    body = exc.read().decode("utf-8", errors="replace")

try:
    result = json.loads(body)
except json.JSONDecodeError:
    result = {"raw_response": body}

print("Upstream parameter rejection test")
print("=" * 42)
print("HTTP status:", status)
print("Response:", json.dumps(result, indent=2))

is_error = status >= 400 and not (
    isinstance(result, dict)
    and result.get("object") == "chat.completion"
)

if is_error:
    print("PASS: Adapter returned an upstream error response.")
else:
    print("INCONCLUSIVE: BitNet accepted or normalized the parameter.")
    print("We will use a different controlled test if necessary.")
