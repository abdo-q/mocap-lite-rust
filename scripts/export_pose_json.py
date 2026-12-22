#!/usr/bin/env python3
"""Extract MediaPipe Pose and optional Hand landmarks to Blender-friendly JSON."""
import argparse
import json
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output motion JSON path")
    parser.add_argument("--model", default="models/pose_landmarker_full.task")
    parser.add_argument("--hand-model", default="models/hand_landmarker.task", help="Optional hand model; skipped when absent")
    parser.add_argument("--face-model", default="models/face_landmarker.task", help="Optional face model for expression blendshapes")
    parser.add_argument("--num-poses", type=int, default=1, help="Maximum people to detect per frame")
    args = parser.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    model_path = Path(args.model).expanduser().resolve()
    hand_model_path = Path(args.hand_model).expanduser().resolve()
    face_model_path = Path(args.face_model).expanduser().resolve()
    if not input_path.is_file():
        raise SystemExit(f"Input video not found: {input_path}")
    if not model_path.is_file():
        raise SystemExit(f"Pose model not found: {model_path}; run python3 tools/download_models.py")

    capture = cv2.VideoCapture(str(input_path))
    if not capture.isOpened():
        raise SystemExit(f"Could not open video: {input_path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 30.0)
    if fps <= 0 or fps > 240:
        fps = 30.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frames = []
    index = 0

    pose_options = vision.PoseLandmarkerOptions(
        base_options=python.BaseOptions(model_asset_path=str(model_path)),
        running_mode=vision.RunningMode.VIDEO,
        num_poses=max(1, min(4, args.num_poses)),
        min_pose_detection_confidence=0.35,
        min_pose_presence_confidence=0.35,
        min_tracking_confidence=0.35,
    )
    hand_landmarker = None
    face_landmarker = None
    if face_model_path.is_file():
        face_options = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(face_model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=False,
            min_face_detection_confidence=0.25,
            min_face_presence_confidence=0.25,
            min_tracking_confidence=0.25,
        )
        face_landmarker = vision.FaceLandmarker.create_from_options(face_options)
    if hand_model_path.is_file():
        hand_options = vision.HandLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=str(hand_model_path)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
            min_hand_detection_confidence=0.25,
            min_hand_presence_confidence=0.25,
            min_tracking_confidence=0.25,
        )
        hand_landmarker = vision.HandLandmarker.create_from_options(hand_options)

    try:
        with vision.PoseLandmarker.create_from_options(pose_options) as pose_landmarker:
            while True:
                ok, frame = capture.read()
                if not ok:
                    break
                timestamp_ms = int(round(index * 1000.0 / fps))
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                pose_result = pose_landmarker.detect_for_video(image, timestamp_ms)
                poses_world = [[{"x": float(p.x), "y": float(p.y), "z": float(p.z), "visibility": float(p.visibility)} for p in pose] for pose in pose_result.pose_world_landmarks]
                poses_2d = [[{"x": float(p.x), "y": float(p.y), "z": float(p.z), "visibility": float(p.visibility)} for p in pose] for pose in pose_result.pose_landmarks]

                face = None
                if face_landmarker is not None:
                    face_result = face_landmarker.detect_for_video(image, timestamp_ms)
                    blendshapes = {}
                    if face_result.face_blendshapes:
                        blendshapes = {c.category_name: float(c.score) for c in face_result.face_blendshapes[0]}
                    face = {"blendshapes": blendshapes}

                hands = []
                if hand_landmarker is not None:
                    hand_result = hand_landmarker.detect_for_video(image, timestamp_ms)
                    for hand_index, hand in enumerate(hand_result.hand_landmarks):
                        categories = hand_result.handedness[hand_index] if hand_index < len(hand_result.handedness) else []
                        label = categories[0].category_name if categories else "Unknown"
                        hands.append({
                            "label": label,
                            "landmarks": [{"x": float(p.x), "y": float(p.y), "z": float(p.z)} for p in hand],
                        })

                row = {"index": index, "time": index / fps, "pose_world": poses_world[0] if poses_world else [], "pose_2d": poses_2d[0] if poses_2d else [], "poses_world": poses_world, "poses_2d": poses_2d, "hands": hands, "face": face}
                frames.append(row)
                index += 1
    finally:
        capture.release()
        if hand_landmarker is not None:
            hand_landmarker.close()
        if face_landmarker is not None:
            face_landmarker.close()

    if not frames:
        raise SystemExit("The input video contains no readable frames.")
    if not any(frame["pose_world"] for frame in frames):
        raise SystemExit("No full-body pose was detected. Try a well-lit video with the person visible head-to-toe.")

    document = {
        "schema": "mocap-lite.pose.v2",
        "source": input_path.name,
        "fps": fps,
        "width": width,
        "height": height,
        "coordinate_note": "Pose world landmarks are meters relative to the hip center; pose and hand image landmarks are normalized 0..1. Hands are optional.",
        "hand_model": hand_model_path.name if hand_model_path.is_file() else None,
        "face_model": face_model_path.name if face_model_path.is_file() else None,
        "num_poses_requested": max(1, min(4, args.num_poses)),
        "frames": frames,
    }
    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(document, separators=(",", ":")), encoding="utf-8")
    detected = sum(bool(frame["pose_world"]) for frame in frames)
    hand_frames = sum(bool(frame["hands"]) for frame in frames)
    face_frames = sum(bool(frame.get("face", {}).get("blendshapes")) for frame in frames)
    max_people = max((len(frame.get("poses_world", [])) for frame in frames), default=0)
    print(f"Exported {index} frames ({detected} with pose, {hand_frames} with hands, {face_frames} with face, max {max_people} people) at {fps:.3f} fps to {output_path}")


if __name__ == "__main__":
    main()
