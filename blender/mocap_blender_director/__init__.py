bl_info = {
    "name": "MoCap Blender Scene Director",
    "author": "mocap-lite contributors",
    "version": (1, 0, 0),
    "blender": (3, 6, 0),
    "location": "View3D > Sidebar > MoCap",
    "description": "Create editable studio scenes and auto-frame animated 3D motion",
    "category": "3D View",
}

import bpy
import json
import math
from pathlib import Path
from mathutils import Vector
from bpy.props import (
    BoolProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    StringProperty,
)
from bpy.types import Operator, Panel, PropertyGroup

GENERATED_COLLECTION = "MoCap Scene Director"


def _default_config_path():
    """Find the repo-level config first; fall back to the copy bundled with the add-on."""
    candidates = [Path(__file__).resolve().parents[1] / "scene_config.json", Path(__file__).with_name("scene_config.json")]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return str(candidates[-1])


def _get_collection(scene):
    col = bpy.data.collections.get(GENERATED_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(GENERATED_COLLECTION)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    return col


def _link_generated(obj, collection):
    for old_collection in list(obj.users_collection):
        old_collection.objects.unlink(obj)
    collection.objects.link(obj)
    return obj


def _clear_generated(collection):
    for obj in list(collection.objects):
        bpy.data.objects.remove(obj, do_unlink=True)


def _set_material(obj, name, color, roughness=0.82, metallic=0.0):
    material = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1.0)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    if principled:
        principled.inputs["Base Color"].default_value = (*color, 1.0)
        principled.inputs["Roughness"].default_value = roughness
        principled.inputs["Metallic"].default_value = metallic
    obj.data.materials.clear()
    obj.data.materials.append(material)


def _setup_world(scene, color):
    world = scene.world or bpy.data.worlds.new("MoCap World")
    scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    if background:
        background.inputs["Color"].default_value = (*color, 1.0)
        background.inputs["Strength"].default_value = 0.8


def _add_area_light(collection, name, location, target, color, energy, size):
    light_data = bpy.data.lights.new(name=name, type="AREA")
    light_data.energy = energy
    light_data.shape = "DISK"
    light_data.size = size
    light_data.color = color
    light_obj = bpy.data.objects.new(name, light_data)
    collection.objects.link(light_obj)
    light_obj.location = location
    direction = Vector(target) - light_obj.location
    if direction.length:
        light_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return light_obj


def _actor_objects(context):
    """Prefer selected actors; otherwise use scene meshes, excluding our own stage objects."""
    excluded = {obj.name for obj in bpy.data.collections.get(GENERATED_COLLECTION, ()).objects} if bpy.data.collections.get(GENERATED_COLLECTION) else set()
    selected = [obj for obj in context.selected_objects if obj.type in {"MESH", "ARMATURE"} and obj.name not in excluded]
    chosen = selected
    if not chosen:
        chosen = [obj for obj in context.scene.objects if obj.type == "MESH" and obj.name not in excluded]
    armatures = [obj for obj in chosen if obj.type == "ARMATURE"]
    for armature in armatures:
        for child in armature.children_recursive:
            if child.type == "MESH" and child not in chosen:
                chosen.append(child)
    meshes = [obj for obj in chosen if obj.type == "MESH"]
    if meshes:
        return meshes
    return armatures


def _world_bounds(scene, objects, depsgraph):
    points = []
    for obj in objects:
        evaluated = obj.evaluated_get(depsgraph)
        if evaluated.type == "MESH" and evaluated.bound_box:
            points.extend(evaluated.matrix_world @ Vector(corner) for corner in evaluated.bound_box)
        elif evaluated.type == "ARMATURE":
            for bone in evaluated.pose.bones:
                points.append(evaluated.matrix_world @ bone.head)
                points.append(evaluated.matrix_world @ bone.tail)
    if not points:
        raise RuntimeError("No visible 3D bounds found. Select the animated character mesh or armature and retry.")
    low = Vector((min(p.x for p in points), min(p.y for p in points), min(p.z for p in points)))
    high = Vector((max(p.x for p in points), max(p.y for p in points), max(p.z for p in points)))
    return low, high


def _sample_frames(start, end, step):
    frames = list(range(start, end + 1, max(1, step)))
    if not frames or frames[-1] != end:
        frames.append(end)
    return frames


def _camera_distance(width, height, lens_mm, margin, aspect):
    # Blender's default 36 mm sensor width / 24 mm sensor height.
    lens = max(1.0, float(lens_mm))
    tan_h = 36.0 / (2.0 * lens)
    tan_v = 24.0 / (2.0 * lens)
    fit_width = (width * 0.5) / tan_h
    fit_height = (height * 0.5) / tan_v
    if aspect < 1.0:
        fit_width *= 1.0 / max(aspect, 0.01)
    return max(fit_width, fit_height, 1.0) * max(1.0, margin)


def _camera_position(center, distance, yaw_degrees, elevation_degrees):
    yaw = math.radians(yaw_degrees)
    elevation = math.radians(max(-80.0, min(80.0, elevation_degrees)))
    horizontal = math.cos(elevation)
    offset = Vector((math.sin(yaw) * horizontal, -math.cos(yaw) * horizontal, math.sin(elevation)))
    return center + offset * distance


def _create_camera(scene, collection, props, objects):
    camera_data = bpy.data.cameras.new("MoCap_Director_Camera")
    camera = bpy.data.objects.new("MoCap_Director_Camera", camera_data)
    collection.objects.link(camera)
    camera.data.lens = props.lens_mm
    camera.data.clip_start = 0.01
    camera.data.clip_end = 10000.0

    target = bpy.data.objects.new("MoCap_Camera_Target", None)
    collection.objects.link(target)
    target.empty_display_type = "SPHERE"
    target.empty_display_size = 0.12
    target.hide_render = True

    track = camera.constraints.new(type="TRACK_TO")
    track.name = "Aim at tracked 3D subject"
    track.target = target
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    scene.camera = camera
    original_frame = scene.frame_current
    frames = _sample_frames(scene.frame_start, scene.frame_end, props.sample_step)
    samples = []
    aspect = max(0.01, props.resolution_x / max(1.0, props.resolution_y))
    depsgraph = bpy.context.evaluated_depsgraph_get()
    try:
        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            depsgraph = bpy.context.evaluated_depsgraph_get()
            low, high = _world_bounds(scene, objects, depsgraph)
            center = (low + high) * 0.5
            size = high - low
            height = max(size.z, size.y, 0.1)
            width = max(size.x, size.y, 0.1)
            distance = _camera_distance(width, height, props.lens_mm, props.margin, aspect)
            position = _camera_position(center, distance, props.yaw_degrees, props.elevation_degrees)
            samples.append((frame, center, position))
    finally:
        scene.frame_set(original_frame)

    if not samples:
        raise RuntimeError("No frames were available to frame.")

    if props.camera_mode == "FIT_CLIP":
        all_centers = [sample[1] for sample in samples]
        center = sum(all_centers, Vector((0.0, 0.0, 0.0))) / len(all_centers)
        # Union bounds for a true whole-clip fit.
        scene.frame_set(scene.frame_start)
        low_all = Vector((float("inf"),) * 3)
        high_all = Vector((float("-inf"),) * 3)
        for frame in frames:
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            low, high = _world_bounds(scene, objects, bpy.context.evaluated_depsgraph_get())
            low_all.x = min(low_all.x, low.x); low_all.y = min(low_all.y, low.y); low_all.z = min(low_all.z, low.z)
            high_all.x = max(high_all.x, high.x); high_all.y = max(high_all.y, high.y); high_all.z = max(high_all.z, high.z)
        center = (low_all + high_all) * 0.5
        size = high_all - low_all
        distance = _camera_distance(max(size.x, size.y, 0.1), max(size.z, size.y, 0.1), props.lens_mm, props.margin, aspect)
        position = _camera_position(center, distance, props.yaw_degrees, props.elevation_degrees)
        target.location = center
        camera.location = position
    else:
        for frame, center, position in samples:
            scene.frame_set(frame)
            target.location = center
            camera.location = position
            target.keyframe_insert(data_path="location", frame=frame, group="Auto Camera Target")
            camera.keyframe_insert(data_path="location", frame=frame, group="Auto Camera Position")
    scene.frame_set(original_frame)
    camera["mocap_director_camera"] = True
    camera["mocap_camera_mode"] = props.camera_mode
    target["mocap_target_note"] = "Keyframed from evaluated 3D bounds of the selected actor. Safe to edit."
    return camera


def _setup_scene(context, props):
    scene = context.scene
    collection = _get_collection(scene)
    _clear_generated(collection)
    _setup_world(scene, props.world_color)

    if props.add_ground:
        bpy.ops.mesh.primitive_plane_add(size=props.ground_size, location=(0.0, 0.0, props.ground_z))
        ground = _link_generated(context.object, collection)
        ground.name = "MoCap_Editable_Ground"
        _set_material(ground, "MoCap_Ground_Material", props.ground_color, roughness=0.92)

    focus = (0.0, 0.0, 1.0)
    _add_area_light(collection, "MoCap_Key_Light", (3.5, -4.0, 5.0), focus, (1.0, 0.82, 0.68), props.key_energy, 4.0)
    _add_area_light(collection, "MoCap_Fill_Light", (-4.0, -2.5, 3.2), focus, (0.58, 0.75, 1.0), props.fill_energy, 5.0)
    _add_area_light(collection, "MoCap_Rim_Light", (0.0, 3.5, 4.5), focus, (0.72, 0.86, 1.0), props.rim_energy, 3.0)

    scene.render.resolution_x = props.resolution_x
    scene.render.resolution_y = props.resolution_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.fps = max(1, props.output_fps)
    scene.render.film_transparent = False
    scene["mocap_director_version"] = "1.0.0"
    scene["mocap_editable_scene"] = True

    actor_objects = _actor_objects(context)
    if not actor_objects:
        raise RuntimeError("Select or import an animated 3D mesh/armature before building the camera. Studio objects were created; no actor was found.")
    camera = _create_camera(scene, collection, props, actor_objects)
    return camera


class MoCapDirectorProperties(PropertyGroup):
    config_path: StringProperty(name="Settings JSON", subtype="FILE_PATH", default=_default_config_path())
    camera_mode: EnumProperty(
        name="Camera mode",
        description="Fit the full motion in one shot or animate the camera to follow the 3D actor",
        items=[
            ("FIT_CLIP", "Fit whole clip", "One editable camera framing that contains the full motion"),
            ("FOLLOW", "Follow motion", "Keyframe camera target and distance from the actor's 3D bounds"),
        ],
        default="FOLLOW",
    )
    yaw_degrees: FloatProperty(name="Yaw (degrees)", default=24.0, min=-180.0, max=180.0)
    elevation_degrees: FloatProperty(name="Elevation", default=12.0, min=-80.0, max=80.0)
    margin: FloatProperty(name="Frame margin", default=1.28, min=1.0, max=3.0)
    sample_step: IntProperty(name="Sample every N frames", default=4, min=1, max=60)
    lens_mm: FloatProperty(name="Lens (mm)", default=50.0, min=12.0, max=200.0)
    world_color: FloatVectorProperty(name="World color", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.025, 0.035, 0.06))
    add_ground: BoolProperty(name="Add editable floor", default=True)
    ground_size: FloatProperty(name="Floor size", default=24.0, min=1.0, max=1000.0)
    ground_z: FloatProperty(name="Floor Z", default=0.0)
    ground_color: FloatVectorProperty(name="Floor color", subtype="COLOR", size=3, min=0.0, max=1.0, default=(0.075, 0.09, 0.13))
    key_energy: FloatProperty(name="Key light", default=1300.0, min=0.0, max=100000.0)
    fill_energy: FloatProperty(name="Fill light", default=850.0, min=0.0, max=100000.0)
    rim_energy: FloatProperty(name="Rim light", default=1000.0, min=0.0, max=100000.0)
    resolution_x: IntProperty(name="Width", default=1280, min=16, max=16384)
    resolution_y: IntProperty(name="Height", default=720, min=16, max=16384)
    output_fps: IntProperty(name="Render FPS", default=30, min=1, max=240)


class MOCAP_OT_load_config(Operator):
    bl_idname = "mocap_director.load_config"
    bl_label = "Load JSON settings"
    bl_description = "Load editable scene defaults from the repository JSON file"

    def execute(self, context):
        props = context.scene.mocap_director
        path = Path(bpy.path.abspath(props.config_path)).expanduser()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            cam = data.get("camera", {})
            world = data.get("world", {})
            stage = data.get("stage", {})
            lights = data.get("lights", {})
            render = data.get("render", {})
            props.camera_mode = cam.get("mode", props.camera_mode)
            props.yaw_degrees = cam.get("yaw_degrees", props.yaw_degrees)
            props.elevation_degrees = cam.get("elevation_degrees", props.elevation_degrees)
            props.margin = cam.get("margin", props.margin)
            props.sample_step = cam.get("sample_step", props.sample_step)
            props.lens_mm = cam.get("lens_mm", props.lens_mm)
            props.world_color = world.get("color", props.world_color)
            props.add_ground = stage.get("ground", props.add_ground)
            props.ground_size = stage.get("ground_size", props.ground_size)
            props.ground_z = stage.get("ground_z", props.ground_z)
            props.ground_color = stage.get("ground_color", props.ground_color)
            props.key_energy = lights.get("key_energy", props.key_energy)
            props.fill_energy = lights.get("fill_energy", props.fill_energy)
            props.rim_energy = lights.get("rim_energy", props.rim_energy)
            props.resolution_x = render.get("resolution_x", props.resolution_x)
            props.resolution_y = render.get("resolution_y", props.resolution_y)
            props.output_fps = render.get("fps", props.output_fps)
            self.report({"INFO"}, f"Loaded settings from {path.name}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, f"Could not load settings: {exc}")
            return {"CANCELLED"}


class MOCAP_OT_setup_scene(Operator):
    bl_idname = "mocap_director.setup_scene"
    bl_label = "Build editable scene + auto camera"
    bl_description = "Add a non-destructive studio stage and frame the selected animated 3D actor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            camera = _setup_scene(context, context.scene.mocap_director)
            self.report({"INFO"}, f"Created editable scene. Active camera: {camera.name}")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class MOCAP_OT_reframe(Operator):
    bl_idname = "mocap_director.reframe"
    bl_label = "Recalculate camera from motion"
    bl_description = "Update only the director camera and target from the selected 3D actor"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        scene = context.scene
        props = scene.mocap_director
        collection = _get_collection(scene)
        camera = next((obj for obj in collection.objects if obj.type == "CAMERA"), None)
        target = next((obj for obj in collection.objects if obj.name == "MoCap_Camera_Target"), None)
        if camera:
            bpy.data.objects.remove(camera, do_unlink=True)
        if target:
            bpy.data.objects.remove(target, do_unlink=True)
        actors = _actor_objects(context)
        if not actors:
            self.report({"ERROR"}, "Select an animated 3D mesh or armature first.")
            return {"CANCELLED"}
        try:
            _create_camera(scene, collection, props, actors)
            self.report({"INFO"}, "Camera reframed from evaluated 3D motion.")
            return {"FINISHED"}
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class MOCAP_PT_director(Panel):
    bl_label = "MoCap Scene Director"
    bl_idname = "MOCAP_PT_scene_director"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MoCap"

    def draw(self, context):
        layout = self.layout
        props = context.scene.mocap_director
        layout.label(text="Select the animated actor first", icon="OUTLINER_OB_ARMATURE")
        layout.prop(props, "config_path")
        layout.operator("mocap_director.load_config", icon="FILE_REFRESH")
        box = layout.box()
        box.label(text="Automatic camera")
        box.prop(props, "camera_mode")
        box.prop(props, "yaw_degrees")
        box.prop(props, "elevation_degrees")
        box.prop(props, "margin")
        box.prop(props, "sample_step")
        box.prop(props, "lens_mm")
        box = layout.box()
        box.label(text="Editable stage")
        box.prop(props, "world_color")
        box.prop(props, "add_ground")
        if props.add_ground:
            box.prop(props, "ground_size")
            box.prop(props, "ground_z")
            box.prop(props, "ground_color")
        box.prop(props, "key_energy")
        box.prop(props, "fill_energy")
        box.prop(props, "rim_energy")
        box = layout.box()
        box.label(text="Render")
        row = box.row(align=True)
        row.prop(props, "resolution_x")
        row.prop(props, "resolution_y")
        box.prop(props, "output_fps")
        layout.operator("mocap_director.setup_scene", icon="SCENE_DATA")
        layout.operator("mocap_director.reframe", icon="CAMERA_DATA")
        layout.label(text="Save with Ctrl+S; all objects remain editable.", icon="INFO")


_CLASSES = (MoCapDirectorProperties, MOCAP_OT_load_config, MOCAP_OT_setup_scene, MOCAP_OT_reframe, MOCAP_PT_director)


def register():
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mocap_director = bpy.props.PointerProperty(type=MoCapDirectorProperties)


def unregister():
    if hasattr(bpy.types.Scene, "mocap_director"):
        del bpy.types.Scene.mocap_director
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
