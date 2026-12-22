"""Rig a static A-pose human model (GLB or FBX) and drive it with mocap-lite pose JSON.

Takes the same arguments as build_animated_avatar.py, plus --model. Waist-up footage is detected
automatically: the legs then stay at rest and the camera frames the upper body.
Joint positions are measured per model; add a PROFILES entry to support another one.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
from build_animated_avatar import load_frames

parser = argparse.ArgumentParser(description=__doc__)
for flag in ("--model", "--motion", "--video", "--blend"):
    parser.add_argument(flag, required=True)
parser.add_argument("--width", type=int, default=1280)
parser.add_argument("--height", type=int, default=720)
parser.add_argument("--fps", type=int, default=30)
parser.add_argument("--samples", type=int, default=8)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
model = Path(args.model).resolve()

# (y, z) for the spine and (x, y, z) for the left limbs, in metres at a model height of 1.975.
PROFILES = {
    "low-poly-male": (
        {"pelvis": (0.02, 1.02), "waist": (0.01, 1.20), "chest": (0.01, 1.38),
         "neck": (0.02, 1.62), "skull": (0.0, 1.73), "top": (-0.02, 1.97)},
        {"clav": (0.04, 0.01, 1.56), "shoulder": (0.23, 0.03, 1.52), "elbow": (0.39, 0.03, 1.30),
         "wrist": (0.55, -0.03, 1.08), "hand": (0.63, -0.07, 0.95), "hip": (0.11, 0.02, 1.00),
         "knee": (0.19, 0.03, 0.60), "ankle": (0.29, 0.07, 0.13), "toe": (0.31, -0.11, 0.025)},
    ),
    "2MScaleModel": (
        {"pelvis": (-0.04, 1.02), "waist": (-0.035, 1.20), "chest": (-0.02, 1.38),
         "neck": (-0.03, 1.60), "skull": (-0.04, 1.72), "top": (-0.05, 1.97)},
        {"clav": (0.04, -0.03, 1.55), "shoulder": (0.20, -0.01, 1.51), "elbow": (0.37, -0.03, 1.36),
         "wrist": (0.53, -0.21, 1.21), "hand": (0.62, -0.34, 1.11), "hip": (0.10, -0.04, 1.00),
         "knee": (0.155, -0.045, 0.56), "ankle": (0.215, 0.005, 0.11), "toe": (0.225, -0.20, 0.025)},
    ),
}
if model.stem not in PROFILES:
    raise SystemExit(f"No joint profile for {model.name}; known models: {', '.join(PROFILES)}")
spine_joints, limb_joints = PROFILES[model.stem]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
if model.suffix.lower() == ".fbx":
    bpy.ops.import_scene.fbx(filepath=str(model))
else:
    bpy.ops.import_scene.gltf(filepath=str(model))
imported = list(scene.objects)
meshes = [o for o in imported if o.type == "MESH"]
for o in meshes:
    world = o.matrix_world.copy()
    o.parent = None
    o.data.transform(world)
    o.matrix_world = Matrix.Identity(4)
for o in imported:
    if o.type != "MESH":
        bpy.data.objects.remove(o)
heights = [v.co.z for o in meshes for v in o.data.vertices]
fit = Matrix.Scale(1.975 / (max(heights) - min(heights)), 4) @ Matrix.Translation((0, 0, -min(heights)))
for o in meshes:
    o.data.transform(fit)
    # GLB splits vertices along hard edges; automatic weights need a connected surface.
    welded = bmesh.new()
    welded.from_mesh(o.data)
    bmesh.ops.remove_doubles(welded, verts=welded.verts, dist=1e-4)
    welded.to_mesh(o.data)
    welded.free()
body = max(meshes, key=lambda o: len(o.data.vertices))


def material(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = 0.8
    return mat


gray = material("Model | neutral gray", (0.36, 0.38, 0.41))
for o in meshes:
    o.data.materials.clear()
    o.data.materials.append(gray)

# The model faces -Y and the character's left is +X.
JOINTS = {name: (0, y, z) for name, (y, z) in spine_joints.items()}
for s, sign in (("L", 1), ("R", -1)):
    for name, (x, y, z) in limb_joints.items():
        JOINTS[f"{name}_{s}"] = (x * sign, y, z)
J = {k: Vector(v) for k, v in JOINTS.items()}

# bone: (parent, head joint, tail joint)
BONES = {
    "hips": (None, "pelvis", "waist"), "spine": ("hips", "waist", "chest"),
    "chest": ("spine", "chest", "neck"), "neck": ("chest", "neck", "skull"),
    "head": ("neck", "skull", "top"),
}
for s in "LR":
    BONES.update({
        f"clav_{s}": ("chest", f"clav_{s}", f"shoulder_{s}"),
        f"upperarm_{s}": (f"clav_{s}", f"shoulder_{s}", f"elbow_{s}"),
        f"forearm_{s}": (f"upperarm_{s}", f"elbow_{s}", f"wrist_{s}"),
        f"hand_{s}": (f"forearm_{s}", f"wrist_{s}", f"hand_{s}"),
        f"thigh_{s}": ("hips", f"hip_{s}", f"knee_{s}"),
        f"shin_{s}": (f"thigh_{s}", f"knee_{s}", f"ankle_{s}"),
        f"foot_{s}": (f"shin_{s}", f"ankle_{s}", f"toe_{s}"),
    })

rig = bpy.data.objects.new("Model_Rig", bpy.data.armatures.new("Model_Rig"))
scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode="EDIT")
for name, (parent, head, tail) in BONES.items():
    bone = rig.data.edit_bones.new(name)
    bone.head, bone.tail = J[head], J[tail]
    if parent:
        bone.parent = rig.data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")

bpy.ops.object.select_all(action="DESELECT")
body.select_set(True)
rig.select_set(True)
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
unweighted = sum(1 for v in body.data.vertices if not v.groups)
print("UNWEIGHTED", unweighted, "of", len(body.data.vertices))
if unweighted > len(body.data.vertices) * 0.01:
    raise SystemExit("Automatic skinning failed")
for o in meshes:
    if o is not body:  # eyes follow the head rigidly
        o.vertex_groups.new(name="head").add(range(len(o.data.vertices)), 1.0, "REPLACE")
        o.parent = rig
        o.modifiers.new("Armature", "ARMATURE").object = rig

data, frames, fps = load_frames(args.motion, args.fps)
# load_frames maps "towards camera" to +Y, but the camera sits at -Y: flip depth.
points = [[Vector((p.x, -p.y, p.z)) for p in pts] for pts, *_ in frames]
# Light temporal smoothing against landmark jitter.
smooth = []
for i in range(len(points)):
    window = [(points[j], w) for j, w in ((i - 1, 1), (i, 2), (i + 1, 1)) if 0 <= j < len(points)]
    total = sum(w for _, w in window)
    smooth.append([sum((f[k] * w for f, w in window), Vector()) / total for k in range(33)])


def visibility(image, joints):
    return min((image[j]["visibility"] for j in joints), default=0) if image else 0


images = [frame[2] for frame in frames]
# Waist-up footage: the ankles are out of sight in most frames.
UPPER = sum(visibility(image, (27, 28)) < 0.5 for image in images) > len(images) / 2
print("MODE", "upper body" if UPPER else "full body")
seen = {}
for s, joints in (("L", (13, 15)), ("R", (14, 16))):
    raw = [max(0.0, min(1.0, (visibility(image, joints) - 0.2) / 0.4)) for image in images]
    windows = [raw[max(0, i - 4):i + 5] for i in range(len(raw))]
    seen[s] = [sum(w) / len(w) for w in windows]


def basis(side, up):
    z = up.normalized()
    x = (side - z * side.dot(z)).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


rest = {name: rig.data.bones[name].matrix_local.copy() for name in BONES}
rest_head_frame = basis(Vector((1, 0, 0)), Vector((0, 0, 1)))
scale = 0.9
rig.scale = (scale,) * 3
for bone in rig.pose.bones:
    bone.rotation_mode = "QUATERNION"
previous = {}
framed = []  # world points the camera has to keep in view

for number, p in enumerate(smooth, start=1):
    def mid(a, b):
        return (p[a] + p[b]) * 0.5
    hips, shoulders = mid(23, 24), mid(11, 12)
    if UPPER:  # hip landmarks are guesses here, so keep the torso upright and follow the shoulders
        side = (p[11] - p[12]).normalized()
        vertical = Vector((0, 0, 1))
        rot = {"hips": Matrix.Identity(3), "chest": basis(side, vertical - side * side.dot(vertical))}
    else:
        rot = {"hips": basis(p[23] - p[24], shoulders - hips), "chest": basis(p[11] - p[12], shoulders - hips)}
    rot["spine"] = rot["hips"].to_quaternion().slerp(rot["chest"].to_quaternion(), 0.5).to_matrix()
    side, forward = p[7] - p[8], p[0] - mid(7, 8)
    # The nose sits below the ears, so pitch the head back up by the same amount.
    rot["head"] = (basis(side, forward.cross(side)) @ rest_head_frame.inverted()
                   @ Matrix.Rotation(math.radians(-15), 3, "X"))
    rot["neck"] = rot["chest"].to_quaternion().slerp(rot["head"].to_quaternion(), 0.5).to_matrix()

    target = {}
    for s, (sh, el, wr, pi, ix, hp, kn, an, toe) in {
        "L": (11, 13, 15, 17, 19, 23, 25, 27, 31), "R": (12, 14, 16, 18, 20, 24, 26, 28, 32),
    }.items():
        target.update({
            f"upperarm_{s}": p[el] - p[sh], f"forearm_{s}": p[wr] - p[el], f"hand_{s}": mid(pi, ix) - p[wr],
        })
        if UPPER:  # arms that leave the frame relax to the sides
            w = seen[s][number - 1]
            sign = 1 if s == "L" else -1
            for part, relaxed in (("upperarm", (0.22 * sign, 0, -1)), ("forearm", (0.08 * sign, -0.15, -1)),
                                  ("hand", (0.02 * sign, -0.15, -1))):
                key = f"{part}_{s}"
                target[key] = Vector(relaxed).normalized().slerp(target[key].normalized(), w)
        else:
            target.update({f"thigh_{s}": p[kn] - p[hp], f"shin_{s}": p[an] - p[kn], f"foot_{s}": p[toe] - p[an]})

    head_pos = {}
    for name, (parent, head, tail) in BONES.items():
        if name.startswith("clav"):
            rot[name] = rot["chest"]
        elif name in target:
            # Swing only: keep the parent's twist, then aim the bone at the landmarks.
            aim = rot[parent] @ (J[tail] - J[head])
            rot[name] = aim.rotation_difference(target[name]).to_matrix() @ rot[parent]
        elif name not in rot:
            rot[name] = rot[parent]
        if parent:
            head_pos[name] = head_pos[parent] + rot[parent] @ (J[head] - J[BONES[parent][1]])
        else:
            head_pos[name] = J["pelvis"].copy() if UPPER else hips / scale

    tips = {name: head_pos[name] + rot[name] @ (J[tail] - J[head]) for name, (_, head, tail) in BONES.items()}
    if not UPPER:  # keep the lowest foot point on the floor
        lift = max(max(J[f"ankle_{s}"].z - head_pos[f"foot_{s}"].z, J[f"toe_{s}"].z - tips[f"foot_{s}"].z)
                   for s in "LR")
        for group in (head_pos, tips):
            for point in group.values():
                point.z += lift
    visible = list(tips.values()) + list(head_pos.values())
    framed.extend(point * scale for point in visible if not UPPER or point.z > 1.0)

    pose = {name: Matrix.Translation(head_pos[name]) @ (rot[name] @ rest[name].to_3x3()).to_4x4() for name in BONES}
    for name, (parent, _, _) in BONES.items():
        if parent:
            local = rest[parent].inverted() @ rest[name]
            matrix = local.inverted() @ pose[parent].inverted() @ pose[name]
        else:
            matrix = rest[name].inverted() @ pose[name]
        bone = rig.pose.bones[name]
        location, rotation, _ = matrix.decompose()
        if name in previous:
            rotation.make_compatible(previous[name])
        previous[name] = rotation
        bone.rotation_quaternion = rotation
        bone.keyframe_insert("rotation_quaternion", frame=number)
        if name == "hips":
            bone.location = location
            bone.keyframe_insert("location", frame=number)

bpy.ops.mesh.primitive_plane_add(size=60)
ground = bpy.context.object
ground.name = "Ground"
ground.data.materials.append(material("Ground", (0.12, 0.14, 0.17)))
scene.world = bpy.data.worlds.new("Studio")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.035, 0.045, 0.065, 1)
for name, location, energy, size in (("Key", (-3, -4, 4), 320, 3), ("Fill", (4, -2, 2.5), 110, 4),
                                     ("Rim", (1, 3, 3.5), 220, 2)):
    light = bpy.data.lights.new(name, "AREA")
    light.energy, light.size = energy, size
    lamp = bpy.data.objects.new(name, light)
    scene.collection.objects.link(lamp)
    lamp.location = location
    lamp.rotation_euler = (Vector((0, 0, 1)) - Vector(location)).to_track_quat("-Z", "Y").to_euler()

# A still, level camera placed far enough back that no frame is cropped.
lens = 50
half_width = 18 / lens
half_height = half_width * args.height / args.width
low = 1.0 * scale if UPPER else 0.0
high = max(point.z for point in framed) + 0.15
center_x = (min(point.x for point in framed) + max(point.x for point in framed)) / 2
center_z = (low + high) / 2
camera_y = min(point.y - max((abs(point.x - center_x) + 0.12) / half_width,
                             (abs(point.z - center_z) + 0.05) / half_height) for point in framed)
camera = bpy.data.objects.new("Camera", bpy.data.cameras.new("Camera"))
camera.data.lens = lens
camera.location = (center_x, camera_y, center_z)
camera.rotation_euler = (math.pi / 2, 0, 0)
scene.collection.objects.link(camera)
scene.camera = camera

scene.frame_start, scene.frame_end = 1, len(frames)
scene.render.fps = max(1, round(fps))
scene.render.resolution_x, scene.render.resolution_y = args.width, args.height
scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
scene.eevee.taa_render_samples = args.samples
scene.render.image_settings.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
video = Path(args.video).resolve()
scene.render.filepath = str(video.with_suffix(""))
scene.render.use_file_extension = True
scene.frame_set(1)
scene["mocap_lite_model"] = model.name
bpy.ops.wm.save_as_mainfile(filepath=str(Path(args.blend).resolve()))
bpy.ops.render.render(animation=True)
print(f"3D avatar video created: {video}", flush=True)
