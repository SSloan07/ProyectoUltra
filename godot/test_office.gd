extends SceneTree
## Prueba de cámara, selección y señal de actividad sin navegador ni GPU.

func _initialize():
    call_deferred("_check_office")


func _check_budget() -> bool:
    var q := preload("res://quality.gd").new()
    var screen := Vector2(1280,720)
    if q.scale_for(screen)!=1. or q.scale_for(screen*3.)>=.5: return false
    if q.select("unknown") or q.select([]) or q.mode!="auto": return false
    for i in 170: q.sample(.05)
    if not q.economical() or q.scale_for(screen)>.81: return false
    var degraded := q.step
    q.sample(3.2)
    if q.step!=degraded: return false
    for i in 980: q.sample(.025)
    if q.step!=0 or q.economical(): return false
    if not q.select("save") or q.scale_for(screen)>=1. or not q.economical(): return false
    if not q.select("detail") or q.scale_for(screen)!=1.: return false
    for i in 150: q.sample(.09)
    return q.step==0 and not q.economical()


func _check_office():
    if not _check_budget():
        push_error("Error al adaptar el presupuesto de renderizado.")
        quit(1)
        return
    var frame_limit := Engine.max_fps
    var scale_3d := root.scaling_3d_scale
    var office = preload("res://office.tscn").instantiate()
    root.add_child(office)
    await process_frame
    var plan = office.atelier
    if not plan or plan.get_child_count()==0:
        push_error("Falta el mobiliario de la maqueta.")
        quit(1)
        return
    for i in 8:
        var figure := load("res://cast/mini%d.res" % i) as ArrayMesh
        if not figure or figure.get_surface_count()!=1 or figure.surface_get_array_index_len(0)>12000:
            push_error("Falta la figura %d o excede el presupuesto de la maqueta." % i)
            quit(1)
            return
        var bounds := figure.get_aabb()
        var height := Vector2(1.02,1.61) if i<4 else Vector2(1.43,2.03)
        if absf(bounds.position.y)>.14 or bounds.size.x>.9 or bounds.end.y<height.x or bounds.end.y>height.y:
            push_error("Proporciones incorrectas en la figura %d." % i)
            quit(1)
            return
    for i in 6:
        var point = office.centers[i] + Vector3.UP*.63
        office._pick(office.camera.unproject_position(point))
        if office.selected != i or office.zoom <= 1:
            push_error("Error al seleccionar sala %d" % i)
            quit(1)
            return
        office._command(["active", office.SLUGS[i]])
        if not office.marker.visible or office.marker.position != office.centers[i]:
            push_error("Error de señal en sala %d" % i)
            quit(1)
            return
        office._command(["home"])
        office._command(["active", ""])
        if office.selected != -1 or office.marker.visible:
            push_error("Error al restablecer la oficina")
            quit(1)
            return
    print("Selección y actividad de las seis salas comprobadas.")
    var model := 0
    for i in 7:
        var crew := []
        for j in [5,4,6,6,4,6,3][i]:
            crew.append({"role":"agent"+str(j), "model":model})
            model += 1
        var id = preload("res://visit.gd").ROOMS[i]
        office._command(["visit", JSON.stringify({"id":id,"crew":crew,"active":"agent1"})])
        await process_frame
        var game = office.visit
        if not game or game.floorplan.actors.size()!=crew.size() or not game.camera.current:
            push_error("Fallo de entrada en "+id)
            quit(1)
            return
        var field = game.lens.get_shader_parameter("irradiance")
        if not field or field.get_size()!=Vector2(832,440) or not field.resource_path.ends_with(id+".res"):
            push_error("Falta la iluminación de "+id)
            quit(1)
            return
        if game.floorplan.actors.agent1.face.visible or not game.floorplan.actors.agent1.distant.visible:
            push_error("Fallo al usar la malla de fondo en "+id)
            quit(1)
            return
        if not game._clear(game.feet) or not game.floorplan.actors.agent1.active:
            push_error("Error de posición o turno en "+id)
            quit(1)
            return
        var start: Vector2 = game.feet
        if game._focus()!="agent0":
            push_error("La entrada no enfoca a la jefatura de "+id+" · "+game._focus())
            quit(1)
            return
        var interact := InputEventKey.new()
        interact.keycode = KEY_E
        interact.pressed = true
        game.handle(interact)
        if game.actor!="agent0":
            push_error("La tecla E no inició la charla en "+id)
            quit(1)
            return
        office._command(["dismiss",""])
        var objects = {"clock":game.Interior.CLOCK,"board":game.Interior.BOARD,"door":game.Interior.EXIT}
        for target in objects:
            game.camera.look_at(objects[target])
            if game._focus()!=target:
                push_error("Fallo de selección de "+target+" en "+id+" · "+game._focus())
                quit(1)
                return
        game.reset()
        var size := root.get_visible_rect().size
        var heading: float = game.yaw
        game._drag(Vector2(.25,-.1)*minf(size.x,size.y))
        if not is_equal_approx(game.yaw,heading-.59) or game.travel<10:
            push_error("No se normalizó el giro a la pantalla")
            quit(1)
            return
        game.reset()
        for actor in game.floorplan.actors.values():
            var shade = actor.face.material_override.get_shader_parameter("occlusion_map")
            if not shade or shade.get_size()!=Vector2(174,512) or not shade.resource_path.ends_with("shade%d.res" % actor.model):
                push_error("Falta la sombra facial de "+actor.role)
                quit(1)
                return
            var eye = actor.to_global(actor.eyes)
            var screen = game.camera.unproject_position(eye)
            if actor.role == "agent0" and game.pick(screen)!=actor.role:
                push_error("Error de selección en "+id)
                quit(1)
                return
            office._command(["talk",actor.role])
            office._command(["answer","2"])
            game._process(.08)
            if actor.distant.visible or not actor.face.visible or not actor.body.visible:
                push_error("Fallo al recuperar el modelo de primer plano en "+id)
                quit(1)
                return
            var direction = game.camera.unproject_position(eye)
            if not actor.engaged or actor.talking<=0 or game.actor!=actor.role or not game.camera.is_position_in_frustum(eye):
                push_error("Fallo de conversación en "+id+" · "+str(direction))
                quit(1)
                return
            office._command(["dismiss",""])
            if game.feet!=start or actor.engaged:
                push_error("No se restauró la cámara")
                quit(1)
                return
        game._move(Vector2(20,0))
        if not game._clear(game.feet) or game.feet.x>game.MAX_X:
            push_error("No se respetaron las paredes")
            quit(1)
            return
        game.reset()
        game._move(Vector2(0,-10))
        if not game._clear(game.feet) or game.feet.y < -2.0:
            push_error("Se atravesó una mesa")
            quit(1)
            return
        var current: Vector2 = game.feet
        var old = game.floorplan
        office._command(["visit",JSON.stringify({"id":id,"crew":crew,"quality":"save","reduced":true})])
        game.talk("agent0",false)
        if game.approach!=0. or game.floorplan!=old or game.feet!=current or Engine.max_fps!=30 or not game.lens.get_shader_parameter("economy"):
            push_error("Cambiar calidad alteró la visita o reactivó el movimiento en "+id)
            quit(1)
            return
        game.dismiss()
    office._command(["map",""])
    if Engine.max_fps!=frame_limit or not is_equal_approx(root.scaling_3d_scale,scale_3d):
        push_error("No se restauró la configuración gráfica del plano.")
        quit(1)
        return
    if office.visit or not office.camera.current or not office.miniature.visible or office.atelier!=plan:
        push_error("No se recuperó el plano")
        quit(1)
        return
    print("Recorrido, colisiones, encuadre y conversación en los siete despachos comprobados.")
    quit(0)
