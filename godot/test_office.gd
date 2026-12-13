extends SceneTree
## Prueba de cámara, selección y señal de actividad sin navegador ni GPU.

func _initialize():
    call_deferred("_check_office")


func _check_office():
    var office = preload("res://office.tscn").instantiate()
    root.add_child(office)
    await process_frame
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
            var eye = actor.to_global(actor.eyes)
            var screen = game.camera.unproject_position(eye)
            if actor.role == "agent0" and game.pick(screen)!=actor.role:
                push_error("Error de selección en "+id)
                quit(1)
                return
            office._command(["talk",actor.role])
            office._command(["answer","2"])
            game._process(.08)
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
    office._command(["map",""])
    if office.visit or not office.camera.current or not office.miniature.visible:
        push_error("No se recuperó el plano")
        quit(1)
        return
    print("Recorrido, colisiones, encuadre y conversación en los siete despachos comprobados.")
    quit(0)
