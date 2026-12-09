# BitNet CPU Builder

A reproducible, CPU-only Docker build for Microsoft's [BitNet b1.58](https://github.com/microsoft/BitNet) inference runtime.

This repository builds a Linux/amd64 runtime image using GitHub Actions. It also includes an optional Windows-hosted API adapter that exposes a limited OpenAI-compatible interface.

## Project components

| Component | Description |
|---|---|
| BitNet CPU Docker image | Compiled CPU inference runtime based on Microsoft's BitNet project |
| GitHub Actions workflow | Automated Docker image build |
| API adapter | Optional Windows-hosted HTTP service with bearer-token authentication |

## 1. Build the Docker image

The Dockerfile uses a multi-stage Ubuntu 24.04 build.

The build:
- Checks out pinned BitNet and llama.cpp source revisions.
- Applies the BitNet b1.58 squared-ReLU activation correction.
- Applies the I2_S AVX2 GEMV overflow patch.
- Compiles the CPU inference binaries.
- Creates a smaller runtime image containing the required binaries and libraries.

The GitHub Actions workflow builds the image. See the repository's **Actions** tab for build runs and available artifacts.

No cloud GPU is required. Inference runs on the CPU.

## 2. Model requirements

The model is not included in the Docker image.

The default runtime expects:

`/app/models/BitNet-b1.58-2B-4T/ggml-model-i2_s.gguf`

Model:
- Repository: [microsoft/BitNet-b1.58-2B-4T-gguf](https://huggingface.co/microsoft/BitNet-b1.58-2B-4T-gguf)
- File: `ggml-model-i2_s.gguf`

Download the model separately and keep it in a host directory that can be mounted into the container.

## 3. Run the inference container

After importing the Docker image artifact produced by the workflow, run it with your image tag.

Example using PowerShell:

```powershell
docker run -d `
  --name bitnet-cpu `
  --restart unless-stopped `
  --memory 4g `
  --cpus 2 `
  -p 127.0.0.1:8092:8080 `
  -v "C:\path\to\models\BitNet-b1.58-2B-4T:/app/models/BitNet-b1.58-2B-4T:ro" `
  YOUR_IMAGE_NAME:TAG
```

Replace:
- `C:\path\to\models\BitNet-b1.58-2B-4T` with your actual model directory.
- `YOUR_IMAGE_NAME:TAG` with the image name and tag from the imported artifact.

The example publishes the service on the Windows host's loopback interface only.

The default container command starts the CPU inference server on port `8080`. The example maps it to host port `8092`.

Check the backend:

```powershell
Invoke-RestMethod http://127.0.0.1:8092/health
```

## 4. OpenAI-compatible API adapter (optional)

The `api-adapter/` directory contains a separate Windows-hosted adapter.

It provides:
- Bearer-token authentication.
- `GET /v1/models`.
- `POST /v1/chat/completions`.
- JSON-object response mode.
- PowerShell startup and shutdown scripts.
- Regression tests.

The adapter communicates with the BitNet inference server over HTTP. It does not modify or manage the Docker inference container.

See:
- [API Adapter README](api-adapter/README.md)
- [API Compatibility and Limitations](api-adapter/API-COMPATIBILITY.md)

## 5. Implementation details

The build pins the upstream source revisions to make the build reproducible.

| Component | Revision |
|---|---|
| Microsoft BitNet | `0b341e582afbf9e1011f24744b554c96a3477eb5` |
| llama.cpp | `390c307752ab78fd8189f359d6954c9ba1be74af` |

The repository includes:
- `Dockerfile` — multi-stage CPU runtime build.
- `bitnet-chat-template.jinja` — BitNet chat prompt template.
- `i2s-gemv-overflow.patch` — I2_S AVX2 GEMV overflow correction.
- `.github/workflows/` — automated build workflow.
- `api-adapter/` — optional Windows API adapter.

## 6. Limitations and security

- CPU-only inference; no GPU acceleration is included.
- The model must be downloaded separately.
- The API adapter implements a limited subset of OpenAI-compatible chat completions.
- Streaming, tool calling, JSON Schema enforcement and multimodal input are not supported by the adapter.
- Model accuracy can be inconsistent on complex technical and coding tasks.
- The example Docker port binding and adapter configuration are intended for local use, not direct public exposure.

Do not expose the inference server or adapter directly to untrusted networks without appropriate security controls.

## Pull the published Docker image

The latest Linux AMD64 CPU image is publicly available on GitHub Container Registry (GHCR).

```powershell
docker pull ghcr.io/gururaider/bitnet-cpu-builder:latest
```

Run the image with your local BitNet model directory mounted read-only:

```powershell
docker run -d `
  --name bitnet-cpu `
  --restart unless-stopped `
  --memory 4g `
  --cpus 2 `
  -p 127.0.0.1:8092:8080 `
  -v "C:\path\to\models:/app/models:ro" `
  ghcr.io/gururaider/bitnet-cpu-builder:latest
```

Replace `C:\path\to\models` with the directory containing the `BitNet-b1.58-2B-4T` model folder.

Check the backend health:

```powershell
Invoke-RestMethod http://127.0.0.1:8092/health
```

**Note:** The example creates a new container named `bitnet-cpu` and uses port `8092`. Choose another available host port if that port is already occupied.

## Acknowledgements

- [Microsoft BitNet](https://github.com/microsoft/BitNet)
- [llama.cpp](https://github.com/ggml-org/llama.cpp)
- [BitNet b1.58 2B 4T GGUF model](https://huggingface.co/microsoft/BitNet-b1.58-2B-4T-gguf)
