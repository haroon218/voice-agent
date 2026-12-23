#!/bin/sh
# Build the language model server and the recognizer for this machine (about 10 minutes on 4 cores).
set -e; cd "$(dirname "$0")/.."; R=$PWD; mkdir -p build bin lib; cd build
[ -d llama.cpp ] || git clone https://github.com/ggml-org/llama.cpp
git -C llama.cpp checkout -q cbe12fcefd4a7380bc3fafce8b91f6309e0f79f4
cmake -S llama.cpp -B llama.cpp/b -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=ON -DLLAMA_CURL=OFF; cmake --build llama.cpp/b -j"$(nproc)" --target llama-server; cp llama.cpp/b/bin/llama-server "$R/bin/"
[ -d transcribe.cpp ] || git clone https://github.com/handy-computer/transcribe.cpp
cd transcribe.cpp; git checkout -q fcdf11ce393741db1bf7a84c9d3b6d74c6684866; git checkout -q -- src; git apply "$R/patches/transcribe-ctc-scores.patch"
cmake -S . -B b -DCMAKE_BUILD_TYPE=Release -DTRANSCRIBE_BUILD_SHARED=ON -DTRANSCRIBE_BUILD_TESTS=OFF -DTRANSCRIBE_BUILD_EXAMPLES=OFF -DGGML_NATIVE=ON; cmake --build b -j"$(nproc)"
cp -L b/src/libtranscribe.so b/ggml/src/libggml-base.so.1 b/ggml/src/libggml-cpu.so.1 b/ggml/src/libggml.so.1 "$R/lib/"
