#!/bin/sh
# Download the models (about 6 GB) into models/. Safe to run again.
set -e; cd "$(dirname "$0")/.."; mkdir -p models/e5 models/rank; H=https://huggingface.co
get() { [ -s "models/$1" ] || { echo "$1"; curl -fL --retry 4 -o "models/$1.part" "$H/$2" && mv "models/$1.part" "models/$1"; }; }
get e4.gguf unsloth/gemma-4-E4B-it-qat-GGUF/resolve/main/gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf
get ggm.gguf umairmukati/urdu-gigaam/resolve/main/urdu-gigaam-Q8_0.gguf
get gg.gguf umairmukati/urdu-gigaam/resolve/main/rights-clear/urdu-gigaam-rights-clear-Q8_0.gguf
get p600.gguf handy-computer/parakeet-tdt-0.6b-v2-gguf/resolve/main/parakeet-tdt-0.6b-v2-Q8_0.gguf
get p110.gguf handy-computer/parakeet-tdt_ctc-110m-gguf/resolve/main/parakeet-tdt_ctc-110m-Q8_0.gguf
get e5/model.onnx intfloat/multilingual-e5-small/resolve/main/onnx/model_qint8_avx512_vnni.onnx
get e5/tokenizer.json intfloat/multilingual-e5-small/resolve/main/onnx/tokenizer.json
get rank/model.onnx cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/main/onnx/model_qint8_avx512_vnni.onnx  # Apache 2.0
get rank/tokenizer.json cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/main/tokenizer.json
mkdir -p models/supertonic; for f in duration_predictor.onnx text_encoder.onnx vector_estimator.onnx vocoder.onnx tts.json unicode_indexer.json; do get supertonic/$f Supertone/supertonic-3/resolve/main/onnx/$f; done
get supertonic/LICENSE Supertone/supertonic-3/resolve/main/LICENSE
mkdir -p models/noor models/bilal  # voices trained on Urdu speech, Apache 2.0, and their vocoder, Apache 2.0
for f in matcha_tts.onnx vocab.json; do get noor/$f AhsanTalal/urdu-matcha-tts-female/resolve/main/$f; get bilal/$f AhsanTalal/urdu-matcha-tts/resolve/main/$f; done
get vocos22.onnx BSC-LT/vocos-mel-22khz/resolve/main/mel_spec_22khz_univ.onnx
# Lighter fallback voices, also used as callers in the tests
V=rhasspy/piper-voices/resolve/main
for v in ur/ur_PK/aegis_female ur/ur_PK/fasih en/en_US/kristin en/en_US/norman; do
  n=$(basename $v); l=$(basename $(dirname $v)); for x in onnx onnx.json; do get $n.$x $V/$v/medium/$l-$n-medium.$x; done
done
cp -n config/langid.json models/langid.json; echo "models ready"
