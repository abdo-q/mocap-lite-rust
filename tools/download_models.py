from pathlib import Path
from urllib.request import urlopen

MODELS = {
    "pose_landmarker_full.task": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task",
    "hand_landmarker.task": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
    "face_landmarker.task": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task",
}

for filename, url in MODELS.items():
    out = Path("models") / filename
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_size > 1_000_000:
        print(filename, "already present; no download needed")
    else:
        print("downloading", filename, "...")
        with urlopen(url) as response:
            out.write_bytes(response.read())
    print(out, out.stat().st_size, "bytes")
