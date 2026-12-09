#!/usr/bin/env python3
import os, sys, zipfile, shutil, urllib.request

OUT = os.path.join("app", "src", "main", "assets", "models")
os.makedirs(OUT, exist_ok=True)
WANT = {"det_10g.onnx", "w600k_r50.onnx"}


def get(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("skip", dest)
        return
    print("downloading", url)
    urllib.request.urlretrieve(url, dest)


def have_all_wanted():
    for n in WANT:
        p = os.path.join(OUT, n)
        if not os.path.exists(p) or os.path.getsize(p) == 0:
            return False
    return True


get("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task",
    os.path.join(OUT, "face_landmarker.task"))

if have_all_wanted():
    print("skip buffalo_l.zip (both detector files already present)")
else:
    zip_path = "tools/buffalo_l.zip"
    get("https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip",
        zip_path)
    with zipfile.ZipFile(zip_path) as z:
        got = set()
        for info in z.infolist():
            base = os.path.basename(info.filename)
            if base in WANT and base not in got:
                with z.open(info) as src, open(os.path.join(OUT, base), "wb") as dst:
                    shutil.copyfileobj(src, dst)
                got.add(base)
                print("extracted", base, info.file_size, "bytes")
        missing = WANT - got
        if missing:
            print("missing from archive:", sorted(missing))
            print("archive contains:", [i.filename for i in z.infolist()])
            sys.exit(1)

get("https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx",
    os.path.join(OUT, "inswapper_128.onnx"))
print("done")
