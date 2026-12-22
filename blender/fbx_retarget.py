"""Rig an unrigged A-pose human FBX and drive it with mocap-lite motion JSON.

blender -b --python fbx_retarget.py -- model.fbx motion.json out.blend
Joint positions are tuned for 2MScaleModel.fbx (height 1.97 m, facing -Y).
"""
import bpy, json, sys, math, argparse
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:]
parser = argparse.ArgumentParser()
parser.add_argument("fbx")
parser.add_argument("motion")
parser.add_argument("blend")
parser.add_argument("--video")
parser.add_argument("--export-fbx")
parser.add_argument("--export-glb")
parser.add_argument("--transparent", action="store_true")
parser.add_argument("--vertical", action="store_true")
args = parser.parse_args(argv)
FBX, MOTION, OUT = args.fbx, args.motion, args.blend
VIDEO = args.video
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=FBX)
scene = bpy.context.scene
meshes = [o for o in scene.objects if o.type == "MESH"]
if not meshes:
    raise RuntimeError("The FBX contains no mesh objects")
bpy.ops.object.select_all(action="DESELECT")
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
body = max(meshes, key=lambda o: len(o.data.vertices))
V = [v.co.copy() for v in body.data.vertices]


def joint(x, z, r=0.045):
    ys = [v.y for v in V if (v.x - x) ** 2 + (v.z - z) ** 2 < r * r]
    return Vector((x, (min(ys) + max(ys)) / 2 if ys else 0.0, z))


J = {"hip": joint(0, 1.04), "chest": joint(0, 1.36), "neck": joint(0, 1.62), "head": joint(0, 1.74), "top": joint(0, 1.95)}
for s, k in (("L", 1), ("R", -1)):
    J["clav" + s] = joint(.04 * k, 1.56); J["sh" + s] = joint(.21 * k, 1.56)
    J["el" + s] = joint(.39 * k, 1.34); J["wr" + s] = joint(.54 * k, 1.20)
    J["tip" + s] = joint(.62 * k, 1.09)
    J["th" + s] = joint(.11 * k, 1.01); J["kn" + s] = joint(.16 * k, .56)
    J["an" + s] = joint(.205 * k, .11)
    J["toe" + s] = Vector((.22 * k, J["an" + s].y - .17, .03))

BONES = [("hips", "hip", "chest", None), ("chest", "chest", "neck", "hips"),
         ("neck", "neck", "head", "chest"), ("head", "head", "top", "neck")]
for s in "LR":
    BONES += [("clav" + s, "clav" + s, "sh" + s, "chest"), ("uarm" + s, "sh" + s, "el" + s, "clav" + s),
              ("farm" + s, "el" + s, "wr" + s, "uarm" + s), ("hand" + s, "wr" + s, "tip" + s, "farm" + s),
              ("thigh" + s, "th" + s, "kn" + s, "hips"), ("shin" + s, "kn" + s, "an" + s, "thigh" + s),
              ("foot" + s, "an" + s, "toe" + s, "shin" + s)]

arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode="EDIT")
for name, a, b, parent in BONES:
    e = arm.data.edit_bones.new(name)
    e.head, e.tail = J[a], J[b]
    if parent:
        e.parent = arm.data.edit_bones[parent]
bpy.ops.object.mode_set(mode="OBJECT")
bpy.ops.object.select_all(action="DESELECT")
body.select_set(True); arm.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.parent_set(type="ARMATURE_AUTO")
loose = sum(1 for v in body.data.vertices if not any(g.weight > 0 for g in v.groups))
print("RIG unweighted vertices:", loose)
if loose > len(V) * 0.01:
    raise SystemExit("RIG automatic weighting failed")
for o in meshes:
    if o is body:
        continue
    o.vertex_groups.new(name="head").add(range(len(o.data.vertices)), 1.0, "REPLACE")
    o.modifiers.new("Armature", "ARMATURE").object = arm
    o.parent = arm

gray = bpy.data.materials.new("Uniform gray")
gray.use_nodes = True
gray.diffuse_color = (.4, .4, .4, 1)
bsdf = gray.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (.4, .4, .4, 1)
bsdf.inputs["Roughness"].default_value = .65
for o in meshes:
    o.data.materials.clear(); o.data.materials.append(gray)
    for p in o.data.polygons:
        p.use_smooth = True

# ---- motion ----
data = json.load(open(MOTION, encoding="utf-8"))
W_img, H_img, src_fps = data["width"], data["height"], data["fps"]
P, I, last, last_i = [], [], None, None
for row in data["frames"]:
    if len(row["pose_world"]) >= 33:
        cur = []
        for i, q in enumerate(row["pose_world"]):
            v = Vector((q["x"], -q["z"], -q["y"]))
            if last and q["visibility"] < .12:
                v = last[i]
            cur.append(v)
        last, last_i = cur, row["pose_2d"]
    if last:
        P.append(last); I.append(last_i)
FPS = 30
n = round(len(P) * FPS / src_fps)


def smooth(seq, c, r=2):
    return seq[max(0, c - r):c + r + 1]


frames, hipx = [], []
for f in range(n):
    c = min(len(P) - 1, round(f * src_fps / FPS))
    w = smooth(P, c)
    frames.append([sum((p[i] for p in w), Vector()) / len(w) for i in range(33)])
    wi = smooth(I, c, 4)
    hipx.append(sum((p[23]["x"] + p[24]["x"]) / 2 for p in wi) / len(wi) * W_img)
legs = sorted(math.hypot((p[23]["x"] - p[27]["x"]) * W_img, (p[23]["y"] - p[27]["y"]) * H_img) for p in I)
m_per_px = (J["thL"] - J["anL"]).length / max(legs[int(len(legs) * .9)], 1e-6)
mid_x = sorted(hipx)[len(hipx) // 2]


def basis(lateral, up):
    z = up.normalized()
    x = (lateral - z * lateral.dot(z)).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


def frame_delta(lat_t, up_t, lat_r, up_r):
    return (basis(lat_t, up_t) @ basis(lat_r, up_r).transposed()).to_quaternion()


def mid(a, b):
    return (a + b) / 2


rest = {b.name: b.matrix_local.to_quaternion() for b in arm.data.bones}
vec = {name: J[b] - J[a] for name, a, b, _ in BONES}
parent = {name: p for name, _, _, p in BONES}
for pb in arm.pose.bones:
    pb.rotation_mode = "QUATERNION"
prev = {}
for f, p in enumerate(frames, start=1):
    hip, sh = mid(p[23], p[24]), mid(p[11], p[12])
    D = {}
    D["hips"] = frame_delta(p[23] - p[24], sh - hip, J["thL"] - J["thR"], vec["hips"])
    D["chest"] = frame_delta(p[11] - p[12], sh - hip, J["shL"] - J["shR"], vec["hips"])
    ears = mid(p[7], p[8]); lat = p[7] - p[8]
    up = (p[0] - ears).cross(lat)
    if up.z < 0: up = -up
    D["head"] = frame_delta(lat, up, Vector((1, 0, 0)), Vector((0, -.25, 1)))
    D["neck"] = D["chest"].slerp(D["head"], .4)

    def swing(name, target):
        base = D[parent[name]]
        D[name] = (base @ vec[name]).rotation_difference(target) @ base

    for s, sh_i, el, wr, pk, ix, hp, kn, an, toe in (("L", 11, 13, 15, 17, 19, 23, 25, 27, 31),
                                                        ("R", 12, 14, 16, 18, 20, 24, 26, 28, 32)):
        D["clav" + s] = D["chest"]
        swing("uarm" + s, p[el] - p[sh_i]); swing("farm" + s, p[wr] - p[el])
        swing("hand" + s, mid(p[pk], p[ix]) - p[wr]); swing("thigh" + s, p[kn] - p[hp])
        swing("shin" + s, p[an] - p[kn]); swing("foot" + s, p[toe] - p[an])

    lows = []
    for s in "LR":
        hip_off = D["hips"] @ (J["th" + s] - J["hip"])
        ankle = hip_off + D["thigh" + s] @ vec["thigh" + s] + D["shin" + s] @ vec["shin" + s]
        toe_pt = ankle + D["foot" + s] @ vec["foot" + s]
        lows += [ankle.z - J["an" + s].z, toe_pt.z - J["toe" + s].z]
    root = Vector(((hipx[f - 1] - mid_x) * m_per_px, J["hip"].y, -min(lows)))

    for name, _, _, par in BONES:
        rel = (D[par].inverted() @ D[name]) if par else D[name]
        q = rest[name].inverted() @ rel @ rest[name]
        if name in prev:
            q.make_compatible(prev[name])
            # Conservative quaternion low-pass filtering reduces visible
            # jitter, especially while the actor turns.
            q = prev[name].slerp(q, 0.65)
        prev[name] = q
        pb = arm.pose.bones[name]
        pb.rotation_quaternion = q
        pb.keyframe_insert("rotation_quaternion", frame=f)
    pb = arm.pose.bones["hips"]
    pb.location = rest["hips"].inverted() @ (root - J["hip"])
    pb.keyframe_insert("location", frame=f)

scene.frame_start, scene.frame_end = 1, n
scene.render.fps = FPS
bpy.ops.mesh.primitive_plane_add(size=40)
floor = bpy.context.object; floor.name = "Ground"
fm = bpy.data.materials.new("Floor"); fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (.12, .14, .17, 1)
floor.data.materials.append(fm)
world = bpy.data.worlds.new("W"); scene.world = world; world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (.035, .045, .065, 1)
for name, loc, energy, size in (("Key", (-3, -4, 4), 320, 3), ("Fill", (4, -2, 2.5), 110, 4), ("Rim", (1, 3, 3.5), 220, 2)):
    l = bpy.data.lights.new(name, "AREA"); l.energy = energy; l.size = size
    o = bpy.data.objects.new(name, l); scene.collection.objects.link(o); o.location = loc
    o.rotation_euler = (Vector((0, 0, 1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
xs = [(h - mid_x) * m_per_px for h in hipx]
cx, span = (min(xs) + max(xs)) / 2, max(xs) - min(xs)
cam = bpy.data.cameras.new("Camera"); cam.lens = 50
co = bpy.data.objects.new("Camera", cam); scene.collection.objects.link(co); scene.camera = co
dist = max(6.8, (span + 2.2) / .72)
co.location = (cx, -dist, 1.35)
co.rotation_euler = (Vector((cx, 0, 1.15)) - co.location).to_track_quat("-Z", "Y").to_euler()
r = scene.render
r.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
r.resolution_x, r.resolution_y = (1080, 1920) if args.vertical else (640, 360)
try: scene.eevee.taa_render_samples = 4
except Exception: pass
scene.render.film_transparent = bool(args.transparent)
scene.render.image_settings.color_mode = "RGBA" if args.transparent else "RGB"
if args.transparent:
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format, r.ffmpeg.codec = "WEBM", "VP9"
else:
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format, r.ffmpeg.codec = "MPEG4", "H264"
scene["mocap_lite_avatar"] = "2MScaleModel FBX auto-rigged and retargeted from MediaPipe Pose"
scene["mocap_lite_source_fbx"] = FBX
scene["mocap_lite_transparent"] = bool(args.transparent)
scene["mocap_lite_vertical_9_16"] = bool(args.vertical)
scene.frame_set(1)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
if args.export_fbx or args.export_glb:
    bpy.ops.object.select_all(action="DESELECT")
    for obj in scene.objects:
        if obj.type in {"ARMATURE", "MESH"}:
            obj.select_set(True)
    if args.export_fbx:
        Path = __import__("pathlib").Path
        Path(args.export_fbx).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.fbx(filepath=args.export_fbx, use_selection=True, add_leaf_bones=False, bake_anim=True)
        print("RIG FBX:", args.export_fbx)
    if args.export_glb:
        Path = __import__("pathlib").Path
        Path(args.export_glb).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=args.export_glb, export_format="GLB", use_selection=True, export_animations=True)
        print("RIG GLB:", args.export_glb)
if VIDEO:
    video_path = str(VIDEO)
    scene.render.filepath = video_path.rsplit(".", 1)[0]
    scene.render.use_file_extension = True
    bpy.ops.render.render(animation=True)
    print("RIG video:", VIDEO)
print("RIG frames:", n)
