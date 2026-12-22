import argparse, cv2, mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

p = argparse.ArgumentParser(); p.add_argument('--input', required=True); p.add_argument('--output', required=True)
a = p.parse_args(); model = 'models/pose_landmarker_full.task'
opts = vision.PoseLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=model), running_mode=vision.RunningMode.VIDEO, num_poses=2, min_pose_detection_confidence=.35, min_pose_presence_confidence=.35, min_tracking_confidence=.35)
links=[(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28),(27,29),(29,31),(28,30),(30,32),(15,17),(15,19),(15,21),(16,18),(16,20),(16,22)]
cap=cv2.VideoCapture(a.input); fps=cap.get(cv2.CAP_PROP_FPS) or 30; w=int(cap.get(3)); h=int(cap.get(4)); scale=min(1.,960/w); W,H=int(w*scale),int(h*scale)
out=cv2.VideoWriter(a.output,cv2.VideoWriter_fourcc(*'mp4v'),fps,(W,H)); n=0
with vision.PoseLandmarker.create_from_options(opts) as lm:
  while True:
    ok,fr=cap.read()
    if not ok: break
    fr=cv2.resize(fr,(W,H)); image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(fr,cv2.COLOR_BGR2RGB)); r=lm.detect_for_video(image,int(n*1000/fps))
    for pose in r.pose_landmarks:
      pts={i:(int(x.x*W),int(x.y*H)) for i,x in enumerate(pose) if x.visibility>.25}
      for x,y in links:
        if x in pts and y in pts: cv2.line(fr,pts[x],pts[y],(0,255,255),3,cv2.LINE_AA)
      for q in pts.values(): cv2.circle(fr,q,5,(0,80,255),-1,cv2.LINE_AA)
    cv2.rectangle(fr,(10,10),(440,52),(0,0,0),-1); cv2.putText(fr,'mocap-lite CPU pose',(20,39),cv2.FONT_HERSHEY_SIMPLEX,.7,(0,255,255),2,cv2.LINE_AA); out.write(fr); n+=1
cap.release(); out.release(); print(f'processed {n} frames')
