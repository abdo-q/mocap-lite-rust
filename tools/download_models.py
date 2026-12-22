from pathlib import Path
from urllib.request import urlopen

url='https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task'
out=Path('models/pose_landmarker_full.task'); out.parent.mkdir(parents=True,exist_ok=True)
if out.exists() and out.stat().st_size > 1000000:
    print('pose model already included; no download needed')
elif not out.exists():
    print('downloading pose model...')
    with urlopen(url) as r: out.write_bytes(r.read())
print(out, out.stat().st_size, 'bytes')
