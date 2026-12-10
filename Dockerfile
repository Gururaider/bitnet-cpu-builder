ARG BITNET_COMMIT=0b341e582afbf9e1011f24744b554c96a3477eb5
ARG LLAMA_COMMIT=390c307752ab78fd8189f359d6954c9ba1be74af

FROM ubuntu:24.04 AS builder

ARG BITNET_COMMIT
ARG LLAMA_COMMIT

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ca-certificates \
    clang-18 \
    cmake \
    git \
    libcurl4-openssl-dev \
    ninja-build \
    pkg-config \
    python3 \
    && rm -rf /var/lib/apt/lists/*

RUN git clone https://github.com/microsoft/BitNet.git /src \
    && git -C /src checkout --detach "${BITNET_COMMIT}" \
    && git -C /src submodule update --init --recursive \
    && test "$(git -C /src rev-parse HEAD)" = "${BITNET_COMMIT}" \
    && test "$(git -C /src/3rdparty/llama.cpp rev-parse HEAD)" = "${LLAMA_COMMIT}"

WORKDIR /src

RUN test "$(grep -Fc 'LLM_FFN_SILU, LLM_FFN_PAR, il);' /src/3rdparty/llama.cpp/src/models/bitnet.cpp)" -eq 1 \
    && sed -i 's/LLM_FFN_SILU, LLM_FFN_PAR, il);/model.arch == LLM_ARCH_BITNET_B158 ? LLM_FFN_RELU_SQR : LLM_FFN_SILU, LLM_FFN_PAR, il);/' /src/3rdparty/llama.cpp/src/models/bitnet.cpp \
    && grep -n 'LLM_FFN_RELU_SQR' /src/3rdparty/llama.cpp/src/models/bitnet.cpp


RUN python3 - <<'PY'
from pathlib import Path

p = Path("/src/3rdparty/llama.cpp/ggml/src/ggml-cpu/quants.c")
s = p.read_text()

old_main = """            __m256i accu32 = _mm256_setzero_si256();
"""
new_main = ""

old_main_acc = """                accu32 = _mm256_add_epi16(accu32, _mm256_add_epi16(xq8_0, xq8_1));
                accu32 = _mm256_add_epi16(accu32, _mm256_add_epi16(xq8_2, xq8_3));
"""
new_main_acc = """                __m256i sum16 = _mm256_add_epi16(
                    _mm256_add_epi16(xq8_0, xq8_1),
                    _mm256_add_epi16(xq8_2, xq8_3));
                accu = _mm256_add_epi32(accu, _mm256_madd_epi16(sum16, one16));
"""

old_tail = """            __m256i accula = _mm256_setzero_si256();
"""
new_tail = ""

old_tail_acc = """                accula = _mm256_add_epi16(accula, _mm256_add_epi16(xq8_0, xq8_1));
                accula = _mm256_add_epi16(accula, _mm256_add_epi16(xq8_2, xq8_3));
"""
new_tail_acc = new_main_acc

old_main_reduce = """            accu = _mm256_add_epi32(_mm256_madd_epi16(accu32, one16), accu);
"""
old_tail_reduce = """            accu = _mm256_add_epi32(accu, _mm256_madd_epi16(accula, one16));
"""

checks = [
    (old_main, 1),
    (old_main_acc, 1),
    (old_tail, 1),
    (old_tail_acc, 1),
    (old_main_reduce, 1),
    (old_tail_reduce, 1),
]

for old, expected in checks:
    actual = s.count(old)
    if actual != expected:
        raise SystemExit(
            f"Expected {expected} occurrence(s), found {actual}: {old!r}"
        )

s = s.replace(old_main, new_main)
s = s.replace(old_main_acc, new_main_acc)
s = s.replace(old_tail, new_tail)
s = s.replace(old_tail_acc, new_tail_acc)
s = s.replace(old_main_reduce, "")
s = s.replace(old_tail_reduce, "")

if s.count("__m256i sum16 = _mm256_add_epi16(") != 2:
    raise SystemExit("Verification failed: expected exactly two sum16 blocks")

if s.count("_mm256_madd_epi16(sum16, one16)") != 2:
    raise SystemExit("Verification failed: expected exactly two widened accumulations")

p.write_text(s)
print("I2_S AVX2 GEMV overflow patch applied and verified.")
PY


RUN python3 - <<'PY'
from pathlib import Path
import re

p = Path("/src/3rdparty/llama.cpp/ggml/src/ggml-cpu/llamafile/sgemm.cpp")
s = p.read_text()

matches = list(re.finditer(
    r'\\bbool\\s+llamafile_sgemm_i2s\\s*\\(',
    s
))

if len(matches) != 1:
    raise SystemExit(
        f"Expected exactly one function definition; found {len(matches)}"
    )

start = matches[0].start()
brace = s.index("{", matches[0].end())

depth = 0
end = None

for i in range(brace, len(s)):
    if s[i] == "{":
        depth += 1
    elif s[i] == "}":
        depth -= 1
        if depth == 0:
            end = i + 1
            break

if end is None:
    raise SystemExit("Could not locate function boundary")

signature = s[start:brace].rstrip()

replacement = signature + """ {
    (void)params;
    (void)m;
    (void)n;
    (void)k;
    (void)A;
    (void)lda;
    (void)B;
    (void)ldb;
    (void)C;
    (void)ldc;
    (void)act_scales;
    (void)act_sums;
    (void)weight_scale;
    return false;
}"""

s = s[:start] + replacement + s[end:]

check = re.search(
    r'\\bbool\\s+llamafile_sgemm_i2s\\s*\\([^)]*\\)\\s*\\{[^}]*return false;',
    s,
    re.S
)

if not check:
    raise SystemExit("Fallback patch verification failed")

p.write_text(s)
print("I2_S fused AVX2 kernel bypass applied and verified.")
PY



RUN cmake -S . -B build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_COMPILER=clang-18 \
    -DCMAKE_CXX_COMPILER=clang++-18 \
    -DBITNET_X86_TL2=OFF \
    -DGGML_NATIVE=OFF \
    -DBUILD_SHARED_LIBS=OFF \
    -DGGML_AVX2=ON \
    -DLLAMA_BUILD_COMMON=ON \
    -DLLAMA_BUILD_TOOLS=ON \
    -DLLAMA_BUILD_EXAMPLES=ON \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_CURL=ON \
    && cmake --build build --config Release --target llama-server llama-cli --parallel 4 \
    && test -x build/bin/llama-server

FROM ubuntu:24.04 AS runtime

ENV DEBIAN_FRONTEND=noninteractive

# Apply available Ubuntu updates to the runtime base before installing dependencies.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libcurl4 \
        libgomp1 \
        libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /src/build/bin/llama-server /usr/local/bin/llama-server

COPY --from=builder /src/build/bin/llama-cli /usr/local/bin/llama-cli

COPY bitnet-chat-template.jinja /app/bitnet-chat-template.jinja

RUN ldd /usr/local/bin/llama-server \
    && ! ldd /usr/local/bin/llama-server | grep -q "not found"

EXPOSE 8080

CMD ["llama-server", "-m", "/app/models/BitNet-b1.58-2B-4T/ggml-model-i2_s.gguf", "-ngl", "0", "-c", "2048", "-t", "2", "--override-kv", "tokenizer.ggml.pre=str:llama-bpe", "--jinja", "--chat-template-file", "/app/bitnet-chat-template.jinja", "--host", "0.0.0.0", "--port", "8080"]
