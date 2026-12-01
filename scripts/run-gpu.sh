#!/bin/bash
# Like docker/run.sh (course code, left unchanged), plus --gpus all, for runs that need the GPU, such as training.
# docker/run.sh takes only TWIN_IMAGE and no extra docker arguments, so it cannot pass --gpus.
#   scripts/run-gpu.sh nvidia-smi
#   TWIN_IMAGE=ar4-train scripts/run-gpu.sh python train.py
cd "$(dirname "$0")/.."
exec docker run --rm -i --gpus all -v "$PWD:/work" -w /work --user "$(id -u):$(id -g)" "${TWIN_IMAGE:-ar4-twin}" "$@"
