extends SceneTree
## Mismo recorrido y resolución para comparar versiones de Godot en esta GPU.
## Ejecutar desde la raíz del repositorio con el controlador gráfico real.
## godot --path godot --resolution 1280x720 --script "$PWD/tools/benchmark.gd"

const FRAMES := 120
const CREW := [
    {"role":"implementacion","model":16},{"role":"backend","model":15},
    {"role":"proteccion","model":17},{"role":"frontend","model":18},
    {"role":"ejecucion","model":19},{"role":"datos","model":20}
]


func _initialize():
    call_deferred("_run")


func _run():
    if DisplayServer.get_name()=="headless":
        push_error("Esta comparación requiere un controlador gráfico.")
        quit(1)
        return
    var office = preload("res://office.tscn").instantiate()
    root.add_child(office)
    await process_frame
    Engine.max_fps = 0
    DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
    var start := Time.get_ticks_msec()
    var settings := {"id":"implementacion","quality":"detail","crew":CREW}
    office._command(["visit",JSON.stringify(settings)])
    var game = office.visit
    print("Resolución ",root.get_visible_rect().size," · escala ",root.scaling_3d_scale,
          " · montar sala ",Time.get_ticks_msec()-start," ms")
    for view in ["Entrada","Ventanas","Conversación"]:
        game.reset()
        game.feet = Vector2(0,3.477)
        game.pitch = -.093
        var yaw := 1.16 if view=="Ventanas" else -.086
        game.yaw = yaw
        if view=="Conversación":
            office._command(["talk","implementacion"])
        # Compilar materiales, estabilizar el acercamiento y fijar el mismo
        # encuadre, independientemente de la versión del recorrido.
        for i in 36: await process_frame
        if view=="Conversación":
            var lead = game.floorplan.actors.implementacion
            game.camera.look_at_from_position(lead.to_global(lead.eyes+Vector3(.137,.025,.955)),
                lead.to_global(lead.eyes+Vector3(0,-.096,0)),Vector3.UP)
        for i in 12: await process_frame
        var ms: Array[float] = []
        var previous := Time.get_ticks_usec()
        var triangles := 0.
        var calls := 0.
        for i in FRAMES:
            game.yaw = yaw+.42*sin(i*TAU/FRAMES)
            await process_frame
            var now := Time.get_ticks_usec()
            ms.append((now-previous)*.001)
            previous = now
            triangles += Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)
            calls += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
        ms.sort()
        var average: float = ms.reduce(func(a,b): return a+b)/FRAMES
        print("%s · %.2f FPS · p50 %.2f ms · p95 %.2f ms · %.0f primitivas · %.0f llamadas · %.1f MiB" %
            [view,1000./average,ms[FRAMES/2],ms[FRAMES*95/100],triangles/FRAMES,calls/FRAMES,
             Performance.get_monitor(Performance.RENDER_VIDEO_MEM_USED)/1048576.])
    quit()
