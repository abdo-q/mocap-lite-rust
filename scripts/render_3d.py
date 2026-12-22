import argparse
from pathlib import Path
import cv2, mediapipe as mp
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

p=argparse.ArgumentParser(); p.add_argument('--input',required=True); p.add_argument('--output',required=True); a=p.parse_args()
model='models/pose_landmarker_full.task'
opts=vision.PoseLandmarkerOptions(base_options=python.BaseOptions(model_asset_path=model), running_mode=vision.RunningMode.VIDEO, num_poses=1, min_pose_detection_confidence=.35, min_pose_presence_confidence=.35, min_tracking_confidence=.35)
links=[(11,12),(11,13),(13,15),(12,14),(14,16),(11,23),(12,24),(23,24),(23,25),(25,27),(24,26),(26,28),(27,29),(29,31),(28,30),(30,32),(15,17),(15,19),(15,21),(16,18),(16,20),(16,22)]
cap=cv2.VideoCapture(a.input); fps=cap.get(cv2.CAP_PROP_FPS) or 30; n=0
fig=plt.figure(figsize=(8,8),dpi=100); ax=fig.add_subplot(111,projection='3d')
Path(a.output).parent.mkdir(parents=True,exist_ok=True)
writer=cv2.VideoWriter(a.output,cv2.VideoWriter_fourcc(*'mp4v'),fps,(800,800))
with vision.PoseLandmarker.create_from_options(opts) as lm:
  while True:
    ok,fr=cap.read()
    if not ok: break
    h,w=fr.shape[:2]; image=mp.Image(image_format=mp.ImageFormat.SRGB,data=cv2.cvtColor(fr,cv2.COLOR_BGR2RGB)); r=lm.detect_for_video(image,int(n*1000/fps)); ax.clear()
    ax.set_xlim(-1.2,1.2); ax.set_ylim(-1.2,1.2); ax.set_zlim(-1.2,1.2); ax.set_xlabel('X'); ax.set_ylabel('Z'); ax.set_zlabel('Y'); ax.set_title('mocap-lite 3D skeleton (CPU)')
    ax.view_init(elev=12,azim=-72); ax.grid(True,alpha=.25)
    if r.pose_world_landmarks:
      pts=r.pose_world_landmarks[0]
      xyz=[(q.x,-q.z,-q.y) for q in pts]
      for i,j in links:
        if pts[i].visibility>.25 and pts[j].visibility>.25:
          ax.plot([xyz[i][0],xyz[j][0]],[xyz[i][1],xyz[j][1]],[xyz[i][2],xyz[j][2]],color='#00c8ff',linewidth=3)
      good=[xyz[i] for i,q in enumerate(pts) if q.visibility>.25]
      if good: ax.scatter([q[0] for q in good],[q[1] for q in good],[q[2] for q in good],c='#ff6b35',s=28)
    fig.canvas.draw(); buf=fig.canvas.buffer_rgba(); frame=cv2.cvtColor(__import__('numpy').asarray(buf),cv2.COLOR_RGBA2BGR); writer.write(frame); n+=1
cap.release(); writer.release(); plt.close(fig); print(f'rendered {n} frames to {a.output}')
