#!/bin/sh
set -eu
cd "$(dirname "$0")"
export MUJOCO_GL=egl
(cd results/2026-12-17 && sha256sum -c SHA256SUMS)
python3 -B -m unittest discover -v
python3 -B results/2026-12-17/review/reconstruct.py
