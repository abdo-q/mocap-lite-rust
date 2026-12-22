extends SceneTree
func _init():
 var scene=load("res://assets/CesiumMan.glb"); var inst=scene.instantiate(); root.add_child(inst); await process_frame; _walk(inst); quit()
func _walk(n):
 if n is AnimationPlayer:
  print('ANIMPLAYER ',n.get_path()); print(n.get_animation_list())
 for c in n.get_children(): _walk(c)
