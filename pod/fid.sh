#!/bin/bash
# fid.sh: the face scorer's venv on the volume (/workspace/fid: insightface buffalo_l, ArcFace on the CPU). Idempotent; a fresh pod builds it in ~2 min.
[ -x /workspace/fid/bin/python ] && [ -d /workspace/fid/models/models/buffalo_l ] && exit 0
python3 -m venv /workspace/fid && /workspace/fid/bin/pip install -q insightface onnxruntime opencv-python-headless
mkdir -p /workspace/fid/models/models
[ -d /root/.insightface/models/buffalo_l ] && cp -r /root/.insightface/models/buffalo_l /workspace/fid/models/models/
exit 0
