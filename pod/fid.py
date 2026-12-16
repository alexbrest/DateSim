"""fid.py <dir>: likeness of every c_*.png in <dir> to ref.png (ArcFace cosine; ~0.85 same picture, >0.5 the same woman, <0.4 a stranger).
Prints a JSON list in file order, null where no face is found. The largest face in a picture counts."""
import sys, json, glob, os, cv2, numpy as np
from insightface.app import FaceAnalysis
d = sys.argv[1]
app = FaceAnalysis(name="buffalo_l", root="/workspace/fid/models", providers=["CPUExecutionProvider"], allowed_modules=["detection", "recognition"])
app.prepare(ctx_id=-1, det_size=(640, 640))
def emb(p):
    im = cv2.imread(p)
    if im is None: return None
    if max(im.shape[:2]) < 1400: im = cv2.resize(im, None, fx=2, fy=2, interpolation=cv2.INTER_LANCZOS4)
    fs = app.get(im)
    return None if not fs else max(fs, key=lambda f: (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])).normed_embedding
r = emb(os.path.join(d, "ref.png"))
out = []
for p in sorted(glob.glob(os.path.join(d, "c_*.png")), key=lambda s: int(os.path.basename(s)[2:-4])):
    e = emb(p); out.append(None if r is None or e is None else round(float(np.dot(r, e)), 3))
print(json.dumps(out))
