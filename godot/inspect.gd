extends SceneTree
func _init():
    var scene = load("res://assets/CesiumMan.glb")
    var inst = scene.instantiate()
    root.add_child(inst)
    await process_frame
    _walk(inst)
    quit()
func _walk(n):
    if n is Skeleton3D:
        print("SKELETON ", n.get_path(), " bones=", n.get_bone_count())
        for i in n.get_bone_count(): print(i, " ", n.get_bone_name(i))
    for c in n.get_children(): _walk(c)
