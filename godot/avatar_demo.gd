extends Node3D

func _ready():
    var packed = load("res://assets/CesiumMan.glb")
    var avatar = packed.instantiate()
    avatar.name = "Avatar"
    add_child(avatar)
    avatar.scale = Vector3(1.8, 1.8, 1.8)
    var anim = avatar.get_node_or_null("AnimationPlayer")
    if anim:
        anim.play("Animation")
    var camera = Camera3D.new()
    camera.position = Vector3(0, 1.1, 4.2)
    add_child(camera)
    camera.look_at(Vector3(0, 1.0, 0), Vector3.UP)
    var light = DirectionalLight3D.new()
    light.rotation_degrees = Vector3(-35, -25, 0)
    light.light_energy = 1.4
    add_child(light)
    var fill = OmniLight3D.new()
    fill.position = Vector3(-2, 2, 2)
    fill.omni_range = 8.0
    fill.light_energy = 3.0
    add_child(fill)
    var floor = MeshInstance3D.new()
    var plane = PlaneMesh.new(); plane.size = Vector2(5, 5)
    floor.mesh = plane
    var mat = StandardMaterial3D.new(); mat.albedo_color = Color("202735")
    floor.material_override = mat
    floor.position.y = -0.05
    add_child(floor)
