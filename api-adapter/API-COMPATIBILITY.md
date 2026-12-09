# BitNet API Compatibility

Version: **0.3.0**

This document describes the implemented and tested API behavior of the standalone BitNet API Adapter.

## 1. Endpoint support

| Endpoint | Status | Authentication |
|---|---|---|
| `GET /` | Supported | None |
| `GET /health` | Supported | None |
| `GET /v1/models` | Supported | Bearer token |
| `POST /v1/chat/completions` | Supported, limited | Bearer token |
| `GET /docs` | Disabled | N/A |
| `GET /redoc` | Disabled | N/A |
| `GET /openapi.json` | Disabled | N/A |

The model list contains one model:

`bitnet`

## 2. Chat completion behavior

Implemented request handling:

- Non-empty `messages` array required.
- Each message must be an object.
- Each message must contain string content.
- Model name is normalized to `bitnet`.
- `max_completion_tokens` is translated to backend `max_tokens`.
- Non-streaming chat completions are supported.
- Standard responses are passed through from the BitNet chat endpoint, with the model name normalized.

### Supported roles

| Role | Standard mode | JSON-object mode |
|---|---|---|
| `user` | Yes | Yes |
| `assistant` | Yes | Yes |
| `system` | No | Yes |
| `developer` | No | Yes |
| Other roles | No | No |

JSON-mode conversations must end with a user message.

Message content must be a string. Typed or multimodal content is not supported.

## 3. Request limits

| Constraint | Limit |
|---|---:|
| Messages per request | 32 |
| Characters per message | 4,096 |
| Total message characters | 8,192 |
| Minimum output tokens | 1 |
| Maximum output tokens | 2,048 |

The adapter rejects requests that specify both `max_tokens` and `max_completion_tokens`.

Invalid values return HTTP 400.

## 4. JSON-object mode

Supported:

```json
{
  "response_format": {
    "type": "json_object"
  }
}
```

Implementation:

1. Converts supported conversation messages into the BitNet prompt format.
2. Applies a JSON grammar to the backend `/completion` request.
3. Parses the generated content as JSON.
4. Requires the parsed result to be an object.
5. Returns an OpenAI-style `chat.completion` response.

Additional JSON-mode parameters:

| Parameter | Validation |
|---|---|
| `temperature` | Numeric, 0 to 2 |
| `top_p` | Numeric, greater than 0 and at most 1 |
| `top_k` | Positive integer |
| `seed` | Integer |
| `stop` | String or array of strings |

JSON mode defaults to 256 output tokens if neither token-limit field is provided.

JSON Schema enforcement is not supported. Requests using `response_format.type = json_schema` return HTTP 501.

## 5. Unsupported features

| Feature | Behavior |
|---|---|
| Streaming | HTTP 501 |
| JSON Schema enforcement | HTTP 501 |
| Tool/function calling | Unsupported |
| Parallel tool calls | Unsupported |
| Vision/image input | Unsupported |
| Audio input/output | Unsupported |
| Video input | Unsupported |
| Typed or multimodal message content | Rejected |
| System/developer roles in standard mode | HTTP 400 |

## 6. Error handling

### Local validation and authentication

| Condition | HTTP status |
|---|---:|
| Missing or invalid bearer token | 401 |
| Invalid message structure or role | 400 |
| Request exceeds configured limits | 400 |
| Unsupported streaming | 501 |
| Unsupported JSON Schema mode | 501 |

FastAPI validation errors may also use its standard error response format.

### Upstream errors

| Condition | HTTP status | Error code |
|---|---:|---|
| Backend HTTP error | Preserved upstream status | `upstream_http_error` |
| Backend connection failure | 502 | `upstream_connection_error` |
| Backend timeout | 504 | `upstream_timeout` |

Upstream POST error bodies are not forwarded. The adapter supplies a generic error message.

The health endpoint returns HTTP 503 when its backend health check fails. Its response uses the generic message `BitNet upstream is unhealthy.` and does not expose the underlying exception details.

## 7. Verified tests

The following behavior has been tested against the running adapter and backend:

| Test | Result |
|---|---|
| Authenticated model listing | Passed |
| Unauthenticated model listing rejected | Passed |
| Standard chat completion | Passed |
| JSON-object completion | Passed |
| `max_completion_tokens` in standard mode | Passed |
| `max_completion_tokens` in JSON mode | Passed |
| Stop finish reason | Passed |
| Length finish reason | Passed |
| Unsupported role validation | Passed |
| Message structure validation | Passed |
| Six request-limit validation cases | Passed |
| Upstream HTTP error mapping | Passed |
| Upstream timeout mapping | Passed |
| Upstream connection error mapping | Passed |
| Health endpoint | Passed |
| Documentation endpoints disabled | Passed |

These tests demonstrate the listed cases only. They do not establish full compatibility with the OpenAI API specification.

## 8. Deployment boundary

Current local endpoints:

- Adapter: `127.0.0.1:8093`
- BitNet backend: `127.0.0.1:8092`

The adapter is a separate Windows-hosted process. It does not control the BitNet container lifecycle.

It has not been integrated into FreeLLMAPI or LiteLLM.

