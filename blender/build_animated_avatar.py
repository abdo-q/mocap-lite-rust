#!/usr/bin/env python3
"""Build an editable, stylized 3D humanoid animation from mocap-lite pose JSON.

Run through Blender: blender -b --python build_animated_avatar.py -- --motion motion.json --video avatar.mp4 --blend avatar.blend
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--motion", required=True)
    parser.add_argument("--video", required=True)
    parser.add_argument("--blend", required=True)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--samples", type=int, default=8)
    return parser.parse_args(argv)


def material(name, rgba, roughness=0.72, metallic=0.0):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.diffuse_color = rgba
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = rgba
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
    return mat


def make_sphere(name, mat, segments=16, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1.0)
    obj = bpy.context.object
    obj.name = name
    obj.data.name = f"{name}_Mesh"
    if mat:
        obj.data.materials.append(mat)
    for polygon in obj.data.polygons:
        polygon.use_smooth = True
    return obj


def place_link(obj, a, b, rx, ry=None, min_half=0.025):
    a, b = Vector(a), Vector(b)
    direction = b - a
    length = direction.length
    obj.location = (a + b) * 0.5
    if length > 1e-5:
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = direction.to_track_quat("Z", "Y")
    obj.scale = (max(0.008, rx), max(0.008, ry if ry is not None else rx), max(min_half, length * 0.5 + min_half * 0.22))


def place_ball(obj, center, scale):
    obj.location = Vector(center)
    obj.scale = scale


def key(obj, frame):
    obj.keyframe_insert(data_path="location", frame=frame, group="Pose")
    obj.keyframe_insert(data_path="rotation_quaternion", frame=frame, group="Pose")
    obj.keyframe_insert(data_path="scale", frame=frame, group="Pose")


def midpoint(a, b):
    return (Vector(a) + Vector(b)) * 0.5


def average(*points):
    return sum((Vector(p) for p in points), Vector((0.0, 0.0, 0.0))) / max(1, len(points))


def load_frames(path, target_fps):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    frames = data.get("frames", [])
    if not frames:
        raise RuntimeError("Motion JSON has no frames")
    first = next((row for row in frames if len(row.get("pose_world", [])) >= 33), None)
    if first is None:
        raise RuntimeError("Motion JSON has no detected full-body pose")
    last_pose = first["pose_world"]
    last_2d = first.get("pose_2d", [])
    result = []
    for row in frames:
        raw = row.get("pose_world", [])
        image = row.get("pose_2d", [])
        if len(raw) >= 33:
            current = []
            for i, point in enumerate(raw[:33]):
                visible = float(point.get("visibility", 1.0))
                if visible < 0.12 and i < len(last_pose):
                    point = last_pose[i]
                current.append((float(point["x"]), float(point["y"]), float(point["z"])))
            last_pose = raw
            if image:
                last_2d = image
        else:
            current = [(float(p["x"]), float(p["y"]), float(p["z"])) for p in last_pose[:33]]
            image = last_2d
        # Convert MediaPipe's right-handed coordinates to Blender (Z up), relative to hips.
        def conv(point):
            return Vector((point[0], -point[2], -point[1]))
        hips = (conv(current[23]) + conv(current[24])) * 0.5
        world = [conv(point) - hips for point in current]
        hip_x = 0.5
        if len(image) >= 25:
            hip_x = (float(image[23].get("x", 0.5)) + float(image[24].get("x", 0.5))) * 0.5
        # Preserve horizontal travel visible in the source video; keep a consistent studio depth.
        root_x = max(-1.2, min(1.2, (hip_x - 0.5) * 1.9))
        foot_z = min(world[i].z for i in (27, 28, 29, 30, 31, 32))
        root = Vector((root_x, 0.0, -foot_z))
        result.append(([p + root for p in world], row.get("index", len(result)), image, row.get("hands", [])))
    source_fps = float(data.get("fps", 30.0) or 30.0)
    target_fps = max(1, int(target_fps))
    target_count = max(1, round(len(result) * target_fps / source_fps))
    result = [result[min(len(result) - 1, round(i * source_fps / target_fps))] for i in range(target_count)]
    data["source_fps"] = source_fps
    data["fps"] = float(target_fps)
    return data, result, float(target_fps)


def main():
    args = parse_args()
    data, frames, fps = load_frames(args.motion, args.fps)
    # This script is run in its own background Blender process; start from a clean scene.
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    # Neutral monochrome human palette: realistic silhouette without clothing colors.
    skin = material("Avatar | neutral gray skin", (0.42, 0.44, 0.46, 1.0), roughness=0.78)
    shirt = material("Avatar | neutral gray torso", (0.34, 0.36, 0.38, 1.0), roughness=0.86)
    pants = material("Avatar | dark gray lower body", (0.24, 0.26, 0.28, 1.0), roughness=0.9)
    shoes = material("Avatar | charcoal gray shoes", (0.11, 0.12, 0.14, 1.0), roughness=0.92)
    hair = material("Avatar | graphite hair", (0.07, 0.08, 0.09, 1.0), roughness=0.95)
    eye_white = material("Avatar | light gray eyes", (0.72, 0.74, 0.76, 1.0), roughness=0.65)
    eye_dark = material("Avatar | near black eyes", (0.018, 0.02, 0.025, 1.0), roughness=0.5)
    mouth_mat = material("Avatar | dark gray mouth", (0.12, 0.13, 0.14, 1.0), roughness=0.72)

    objects = {}
    def ball(name, mat, scale):
        obj = make_sphere(name, mat)
        objects[name] = obj
        return obj
    def link(name, mat):
        obj = make_sphere(name, mat)
        objects[name] = obj
        return obj

    ball("Avatar_Torso_Shirt", shirt, (0.20, 0.125, 0.30))
    ball("Avatar_Pelvis", pants, (0.19, 0.12, 0.12))
    link("Avatar_Neck", skin)
    head = ball("Avatar_Head", skin, (0.13, 0.115, 0.17))
    # Keep facial features as separate world-space objects so the head's scale does not shrink them.
    face_features = {}
    def face_feature(name, mat, local_pos, local_scale):
        obj = make_sphere(name, mat, 12, 8)
        objects[name] = obj
        face_features[name] = (Vector(local_pos), Vector(local_scale))
        return obj
    face_feature("Avatar_Hair", hair, (0.0, 0.002, 0.105), (0.132, 0.12, 0.075))
    for side, x in (("L", -0.045), ("R", 0.045)):
        face_feature(f"Avatar_EyeWhite_{side}", eye_white, (x, -0.101, 0.018), (0.022, 0.012, 0.018))
        face_feature(f"Avatar_Eye_{side}", eye_dark, (x, -0.112, 0.018), (0.010, 0.007, 0.011))
    face_feature("Avatar_Nose", skin, (0.0, -0.117, -0.012), (0.018, 0.023, 0.027))
    face_feature("Avatar_Mouth", mouth_mat, (0.0, -0.108, -0.061), (0.027, 0.009, 0.006))

    for side in ("L", "R"):
        link(f"Avatar_UpperArm_{side}", shirt)
        link(f"Avatar_Forearm_{side}", skin)
        ball(f"Avatar_Palm_{side}", skin, (0.048, 0.027, 0.065))
        link(f"Avatar_Thigh_{side}", pants)
        link(f"Avatar_Shin_{side}", pants)
        link(f"Avatar_Shoe_{side}", shoes)
        for finger in ("Thumb", "Index", "Middle", "Ring", "Pinky"):
            link(f"Avatar_{finger}_{side}", skin)

    # Use smooth, linear keyframes for responsive per-frame tracking.
    for obj in objects.values():
        if obj.animation_data and obj.animation_data.action:
            obj.animation_data_clear()

    for frame_no, (points, original_index, image_landmarks, hand_landmarks) in enumerate(frames, start=1):
        p = points
        hip = midpoint(p[23], p[24])
        shoulders = midpoint(p[11], p[12])
        head_center = Vector(p[0]) + Vector((0.0, 0.0, 0.11))
        place_link(objects["Avatar_Torso_Shirt"], hip, shoulders, max(0.16, (Vector(p[11])-Vector(p[12])).length * 0.56), 0.13, 0.10)
        place_ball(objects["Avatar_Pelvis"], hip, (0.17, 0.12, max(0.09, (Vector(p[23])-Vector(p[24])).length * 0.40)))
        place_link(objects["Avatar_Neck"], shoulders, head_center, 0.075, 0.075, 0.035)
        place_ball(head, head_center, (0.13, 0.115, 0.17))
        for feature_name, (offset, feature_scale) in face_features.items():
            place_ball(objects[feature_name], head_center + offset, feature_scale)

        for side, shoulder, elbow, wrist, hip_i, knee, ankle, foot_idx in (
            ("L", 11, 13, 15, 23, 25, 27, 31),
            ("R", 12, 14, 16, 24, 26, 28, 32),
        ):
            arm_upper = objects[f"Avatar_UpperArm_{side}"]
            arm_lower = objects[f"Avatar_Forearm_{side}"]
            place_link(arm_upper, p[shoulder], p[elbow], 0.075, 0.075, 0.04)
            place_link(arm_lower, p[elbow], p[wrist], 0.055, 0.055, 0.035)
            # Prefer the official 21-point Hand Landmarker output. It is image-space,
            # so project the measured spread into a stable local 3D plane at the wrist.
            hand = next((h for h in hand_landmarks if h.get("label", "").lower().startswith("left" if side == "L" else "right")), None)
            if hand and len(hand.get("landmarks", [])) >= 21 and len(image_landmarks) >= 17:
                lm = hand["landmarks"]
                wrist_2d = lm[0]
                arm_length = max((Vector(p[wrist]) - Vector(p[elbow])).length, 0.08)
                spread = max(arm_length * 0.70, 0.075)
                def hand_point(index):
                    dx = float(lm[index]["x"]) - float(wrist_2d["x"])
                    dy = float(lm[index]["y"]) - float(wrist_2d["y"])
                    return Vector(p[wrist]) + Vector((dx * spread, 0.0, -dy * spread))
                palm = hand_point(9)
                finger_ends = {"Thumb": hand_point(4), "Index": hand_point(8), "Middle": hand_point(12), "Ring": hand_point(16), "Pinky": hand_point(20)}
            else:
                tips = (17, 19, 21) if side == "L" else (18, 20, 22)
                tip_points = [Vector(p[i]) for i in tips]
                palm = Vector(p[wrist]).lerp(average(*tip_points), 0.48)
                pinky, index, thumb = tip_points[0], tip_points[1], tip_points[2]
                middle = palm.lerp((pinky + index) * 0.5, 1.15)
                ring = palm.lerp(pinky.lerp(index, 0.36), 1.12)
                finger_ends = {"Thumb": thumb, "Index": index, "Middle": middle, "Ring": ring, "Pinky": pinky}
            place_ball(objects[f"Avatar_Palm_{side}"], palm, (0.045, 0.029, 0.055))
            for finger_name, endpoint in finger_ends.items():
                start = palm.lerp(endpoint, 0.22)
                place_link(objects[f"Avatar_{finger_name}_{side}"], start, endpoint, 0.012 if finger_name != "Thumb" else 0.014, 0.012, 0.018)

            place_link(objects[f"Avatar_Thigh_{side}"], p[hip_i], p[knee], 0.095, 0.09, 0.05)
            place_link(objects[f"Avatar_Shin_{side}"], p[knee], p[ankle], 0.068, 0.068, 0.04)
            toe = Vector(p[foot_idx])
            shoe_end = toe + Vector((0.0, -0.09, -0.005))
            place_link(objects[f"Avatar_Shoe_{side}"], p[ankle], shoe_end, 0.075, 0.045, 0.025)

        for obj in objects.values():
            key(obj, frame_no)

    scene = bpy.context.scene
    scene.frame_start = 1
    scene.frame_end = len(frames)
    scene.frame_set(1)
    scene.render.fps = max(1, round(fps))
    scene.render.fps_base = scene.render.fps / fps if fps > 0 else 1.0
    scene.render.resolution_x = args.width
    scene.render.resolution_y = args.height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    scene.render.film_transparent = False

    # Add the project's editable studio, lighting and automatic camera to the generated avatar.
    repo = Path(args.repo).expanduser().resolve()
    import_path = str(repo / "blender")
    if import_path not in sys.path:
        sys.path.insert(0, import_path)
    import mocap_blender_director as director
    if not hasattr(bpy.types.Scene, "mocap_director"):
        director.register()
    props = scene.mocap_director
    config_file = repo / "blender" / "scene_config.json"
    if config_file.is_file():
        props.config_path = str(config_file)
        bpy.ops.mocap_director.load_config()
    props.camera_mode = "FOLLOW"
    props.sample_step = max(1, min(8, math.ceil(len(frames) / 80)))
    props.resolution_x = args.width
    props.resolution_y = args.height
    props.output_fps = max(1, round(fps))
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects.values():
        obj.select_set(True)
    bpy.context.view_layer.objects.active = head
    bpy.ops.mocap_director.setup_scene()

    scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
    try:
        scene.eevee.taa_render_samples = args.samples
    except Exception:
        pass
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
    try:
        scene.render.ffmpeg.audio_codec = "NONE"
    except Exception:
        pass
    video_path = Path(args.video).expanduser().resolve()
    blend_path = Path(args.blend).expanduser().resolve()
    video_path.parent.mkdir(parents=True, exist_ok=True)
    blend_path.parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = str(video_path.with_suffix(""))
    scene.render.use_file_extension = True
    scene["mocap_lite_avatar"] = "Neutral gray human silhouette, animated from MediaPipe Pose + optional Hand Landmarker"
    scene["mocap_lite_hand_tracking"] = "Official 21-point Hand Landmarker when hand_landmarker.task is available; Pose fallback otherwise"
    scene["source_motion_json"] = str(Path(args.motion).resolve())
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path))
    print(f"Rendering {len(frames)} frames at {fps:.3f} fps (source {data.get('source_fps', fps):.3f}) to {video_path}", flush=True)
    bpy.ops.render.render(animation=True)
    print(f"3D avatar video created: {video_path}", flush=True)


if __name__ == "__main__":
    main()
