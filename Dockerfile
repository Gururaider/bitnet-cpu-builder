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

# Correct the FFN activation for Microsoft's BitNet-b1.58-2B-4T model.
RUN test "$(grep -Fc 'LLM_FFN_SILU, LLM_FFN_PAR, il);' 3rdparty/llama.cpp/src/models/bitnet.cpp)" -eq 1 \
    && sed -i 's/LLM_FFN_SILU, LLM_FFN_PAR, il);/LLM_FFN_RELU_SQR, LLM_FFN_PAR, il);/' \
       3rdparty/llama.cpp/src/models/bitnet.cpp \
    && grep -F 'LLM_FFN_RELU_SQR, LLM_FFN_PAR, il);' \
       3rdparty/llama.cpp/src/models/bitnet.cpp

RUN cmake -S . -B build -G Ninja \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_C_COMPILER=clang-18 \
    -DCMAKE_CXX_COMPILER=clang++-18 \
    -DBITNET_X86_TL2=OFF \
    -DGGML_NATIVE=OFF \
    -DBUILD_SHARED_LIBS=OFF \
    -DLLAMA_BUILD_COMMON=ON \
    -DLLAMA_BUILD_TOOLS=ON \
    -DLLAMA_BUILD_EXAMPLES=OFF \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_CURL=ON \
    && cmake --build build --config Release --target llama-server --parallel 4 \
    && test -x build/bin/llama-server

FROM ubuntu:24.04 AS runtime

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    libcurl4 \
    libgomp1 \
    libstdc++6 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder /src/build/bin/llama-server /usr/local/bin/llama-server

RUN ldd /usr/local/bin/llama-server \
    && ! ldd /usr/local/bin/llama-server | grep -q "not found"

EXPOSE 8080

CMD ["llama-server", "-m", "/app/models/BitNet-b1.58-2B-4T/ggml-model-i2_s.gguf", "-ngl", "0", "-c", "2048", "-t", "2", "--host", "0.0.0.0", "--port", "8080"]
