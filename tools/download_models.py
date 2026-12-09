#!/usr/bin/env python3
import os, zipfile, shutil, urllib.request

OUT = os.path.join("app", "src", "main", "assets", "models")
os.makedirs(OUT, exist_ok=True)

def get(url, dest):
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        print("skip", dest); return
    print("downloading", url)
    urllib.request.urlretrieve(url, dest)

get("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task",
    os.path.join(OUT, "face_landmarker.task"))

zip_path = "tools/buffalo_l.zip"
get("https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip", zip_path)
with zipfile.ZipFile(zip_path) as z:
    for name in ("det_10g.onnx", "w600k_r50.onnx"):
        with z.open("buffalo_l/" + name) as src, open(os.path.join(OUT, name), "wb") as dst:
            shutil.copyfileobj(src, dst)

get("https://huggingface.co/ezioruan/inswapper_128.onnx/resolve/main/inswapper_128.onnx",
    os.path.join(OUT, "inswapper_128.onnx"))
print("done")
