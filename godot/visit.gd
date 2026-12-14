extends Node3D
## Recorrido a pie con cámara de conversación independiente de la posición del visitante.

const Interior = preload("res://salon.gd")
const ROOMS := ["planificacion","analisis","diseno","implementacion","pruebas","mantenimiento","direccion"]
const SPEED := 2.46
const RADIUS := .226
const MAX_X := Interior.WIDTH*.5-.46
const MAX_Z := Interior.DEPTH*.5-.65
const EXIT := "door"
const CLOCK := "clock"
const BOARD := "board"
var room := ""
var actor := ""
var picked := ""
var bridge
var floorplan: Interior
var camera := Camera3D.new()
var softbox := OmniLight3D.new()
var lens := ShaderMaterial.new()
var quality := preload("res://quality.gd").new()
var default_scale := 1.
var default_limit := 40
var approach := 0.
var report_in := 0.
var feet := Vector2(0,3.477)
var yaw := 0.0
var pitch := -.093
var phase := 0.0
var dragging := false
var travel := 0.0
var touch_id := -1
var reduced := false
var frozen := false
var stick := Vector2.ZERO
var speed := 0.0
var hover := Vector2(-1,-1)
var keys := {}
var obstacles: Array[Rect2] = []
var scene_time := 0.0


func _ready():
    default_limit = Engine.max_fps
    default_scale = get_viewport().scaling_3d_scale
    get_viewport().size_changed.connect(_resize)
    add_child(camera)
    camera.near = .042
    camera.far = 60
    var env := Environment.new()
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color("a2c9e8")
    env.ambient_light_energy = .27
    env.background_mode = Environment.BG_SKY
    var sky := Sky.new()
    var horizon := ProceduralSkyMaterial.new()
    horizon.sky_horizon_color = Color("ffeac8")
    horizon.ground_horizon_color = Color("e4d9c9")
    horizon.sky_top_color = Color("608da0")
    horizon.sky_curve = .29
    horizon.sun_angle_max = 0
    sky.sky_material = horizon
    env.sky = sky
    env.ambient_light_sky_contribution = 0
    env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
    var film := MeshInstance3D.new()
    var screen := QuadMesh.new()
    screen.size = Vector2(2.,2.)
    lens.shader = preload("res://interior/lens.gdshader")
    lens.set_shader_parameter("slope",Interior.slope())
    lens.render_priority = -126
    screen.material = lens
    film.mesh = screen
    film.extra_cull_margin = 30.
    film.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    camera.add_child(film)
    camera.environment = env
    # Relleno suave junto a la cámara para los rostros a contraluz. El alcance
    # evita iluminar la pared o los compañeros del fondo.
    camera.add_child(softbox)
    softbox.position = Vector3(-.54,.28,-.48)
    softbox.omni_range = 1.26
    softbox.omni_attenuation = .83
    softbox.light_color = Color("ffe6ce")
    softbox.light_energy = .63
    softbox.light_specular = .43
    softbox.visible = false
    _apply_quality()


func _exit_tree():
    get_viewport().scaling_3d_scale = default_scale
    Engine.max_fps = default_limit


func _resize():
    quality.restart()
    _apply_quality()
    if not actor.is_empty(): _portrait()


func _apply_quality():
    var screen := get_viewport()
    if bridge and OS.has_feature("web"):
        # El lienzo CSS conserva su tamaño. Reducir directamente el búfer de
        # WebGL evita otro escalado intermedio en cada fotograma.
        screen.scaling_3d_scale = 1.
        bridge.resolution(quality.factor())
    else:
        screen.scaling_3d_scale = quality.scale_for(screen.get_visible_rect().size)
    lens.set_shader_parameter("economy",quality.economical())
    Engine.max_fps = 30 if quality.mode=="save" else default_limit


func enter(settings: Dictionary, pipe = null):
    if not settings.get("id","") in ROOMS:
        return
    var first := room.is_empty()
    bridge = pipe
    reduced = settings.get("reduced",false)
    if quality.select(settings.get("quality","auto")) or first: _apply_quality()
    if settings.id != room:
        room = settings.id
        quality.restart()
        if floorplan:
            floorplan.free()
        floorplan = Interior.new()
        add_child(floorplan)
        lens.set_shader_parameter("irradiance",load("res://interior/light/%s.res" % room))
        floorplan.build(ROOMS.find(room),settings.crew)
        obstacles.clear()
        for r in floorplan.obstacles:
            obstacles.append(r.grow(RADIUS))
        reset()
        camera.make_current()
    floorplan.mark(settings.get("active",""))


func reset():
    release()
    var host: Vector3 = floorplan.positions[0][0]
    feet = Vector2(0. if room=="direccion" else -.61*signf(host.x),3.477)
    yaw = -signf(host.x)*(.225 if room=="direccion" else .299)
    pitch = -.105
    phase = 0.0
    frozen = false
    dismiss()


func release():
    dragging = false
    touch_id = -1
    stick = Vector2.ZERO
    keys.clear()
    speed = 0
    hover = Vector2(-1,-1)


func dismiss():
    if not actor.is_empty() and floorplan.actors.has(actor):
        var person = floorplan.actors[actor]
        person.engaged = false
        person.talking = 0
    actor = ""
    softbox.visible = false
    lens.set_shader_parameter("focus_distance",0.)
    release()
    _walk_view()
    _hint(_focus())


func talk(id: String, notify := true):
    if id == EXIT:
        if bridge: bridge.leave()
        return
    if id in [CLOCK,BOARD]:
        release()
        if bridge: bridge.inspect(id)
        return
    if not floorplan.actors.has(id):
        return
    release()
    if not actor.is_empty():
        floorplan.actors[actor].engaged = false
    actor = id
    approach = 0. if reduced else 1.
    softbox.visible = true
    var person = floorplan.actors[id]
    person.engaged = true
    person.respond(1.7)
    _portrait()
    _hint("")
    if bridge and notify:
        bridge.talk(actor)


func _portrait():
    var person = floorplan.actors[actor]
    var eye: Vector3 = person.eyes
    var side := (.293 if person.seated else .389)*(-1. if person.number%3==0 else 1.)
    var ease := approach*approach
    var front := (1.074 if person.seated else .886)+.153*ease
    side += .046*signf(side)*ease
    var above := .071 if person.seated else .008
    var aspect := get_viewport().get_visible_rect().size.aspect()
    var space := clampf((aspect-.94)*.105,0.,.08)*signf(side)
    camera.look_at_from_position(person.to_global(eye+Vector3(side,above,front)),
        person.to_global(eye+Vector3(space,-.084,0)),Vector3.UP)
    camera.fov = 34.0
    lens.set_shader_parameter("focus_distance",Vector2(front,side).length())


func _walk_view():
    var sway := 0.0 if reduced else sin(phase*2.0)*.013*speed
    camera.position = Vector3(feet.x,1.59+sway,feet.y)
    camera.rotation = Vector3(pitch,yaw,0)
    var aspect := get_viewport().get_visible_rect().size.aspect()
    camera.fov = clampf(61.0/maxf(.79,aspect*.65),53,77)


func _clear(at_point: Vector2) -> bool:
    if absf(at_point.x)>MAX_X or absf(at_point.y)>MAX_Z:
        return false
    for rect in obstacles:
        if rect.has_point(at_point):
            return false
    return true


func _move(delta: Vector2):
    # Separar los ejes deja deslizarse junto a una mesa. Los subpasos impiden
    # atravesar una silla si el navegador estuvo ocupado varios fotogramas.
    var steps := maxi(1,ceili(delta.length()/.083))
    var step := delta/steps
    for i in steps:
        var next := feet+Vector2(step.x,0)
        if _clear(next): feet = next
        next = feet+Vector2(0,step.y)
        if _clear(next): feet = next


func _process(dt):
    if not floorplan or not is_visible_in_tree(): return
    var delta := minf(dt,.084)
    scene_time += delta
    if not frozen and quality.sample(dt): _apply_quality()
    if bridge and frozen:
        report_in -= dt
        if report_in<=0.:
            var screen := get_viewport()
            var pixels := screen.get_visible_rect().size*screen.scaling_3d_scale
            bridge.video(Engine.get_frames_per_second(),int(pixels.x),int(pixels.y))
            report_in = 1.0
    if not actor.is_empty() and approach>0.:
        approach = 0. if reduced else maxf(0.,approach-delta/.34)
        _portrait()
    if actor.is_empty() and not frozen:
        var rotate := float(keys.has(KEY_LEFT))-float(keys.has(KEY_RIGHT))
        var move := Vector2(float(keys.has(KEY_D))-float(keys.has(KEY_A)),
            float(keys.has(KEY_S) or keys.has(KEY_DOWN))-float(keys.has(KEY_W) or keys.has(KEY_UP)))+stick
        yaw += rotate*delta*1.84
        pitch = clampf(pitch+(float(keys.has(KEY_PAGEUP))-float(keys.has(KEY_PAGEDOWN)))*delta,-1.16,.98)
        var previous := feet
        if move.length_squared() > .001:
            _move(move.limit_length().rotated(-yaw)*delta*SPEED)
        if move.length_squared() > .001 or rotate:
            hover = Vector2(-1,-1)
        speed = lerpf(speed,float(feet != previous),delta*9)
        phase += delta*5.67*speed
        _walk_view()
        _hint(_focus())
    floorplan.tick(delta,camera.position,reduced)


func _hint(target: String):
    if picked == target: return
    picked = target
    if bridge: bridge.hint(target)


func pick(pixel: Vector2) -> String:
    # Intersección analítica del rayo con el volumen de cada intérprete.
    # Al solaparse dos personas se elige el primer plano.
    var ray := camera.project_ray_normal(pixel)
    var origin := camera.global_position
    var nearest := INF
    var hit := ""
    for id in floorplan.actors:
        var person = floorplan.actors[id]
        var anchor: Vector3 = person.global_position
        var eye: Vector3 = person.to_global(person.eyes)
        var offset := Vector2(anchor.x-origin.x,anchor.z-origin.z)
        var flat := Vector2(ray.x,ray.z)
        var distance := offset.dot(flat)/maxf(flat.length_squared(),.0001)
        if distance < .01 or distance >= nearest: continue
        var diff := (offset-flat*distance).length()
        var y := origin.y+ray.y*distance
        if diff < .267+minf(distance*.014,.092) and y <= eye.y+.20 and y>.10:
            if person.seated and y < .74: continue
            nearest = distance
            hit = id
    if not hit.is_empty():
        return hit
    if ray.z>.01:
        var point := origin+ray*((Interior.EXIT.z-origin.z)/ray.z)
        if absf(point.x)<.958 and point.y>=0 and point.y<2.92:
            return EXIT
    if ray.z<-.01:
        var point := origin+ray*((Interior.CLOCK.z-origin.z)/ray.z)
        if point.distance_to(Interior.CLOCK) < .44:
            return CLOCK
    if ray.x>.01:
        var point := origin+ray*((Interior.BOARD.x-origin.x)/ray.x)
        if absf(point.z)<1.83 and absf(point.y-Interior.BOARD.y)<.97:
            return BOARD
    return ""


func _focus() -> String:
    if hover.x>=0 and not dragging:
        var under_mouse := pick(hover)
        if not under_mouse.is_empty(): return under_mouse
    var center := get_viewport().get_visible_rect().size*.5
    var direct := pick(center)
    if not direct.is_empty(): return direct
    var nearest := 3.55
    var focus := ""
    for id in floorplan.actors:
        var p: Vector3 = floorplan.actors[id].global_position+Vector3.UP*1.31
        var delta := p-camera.position
        var distance := delta.length()
        if distance>=nearest or -camera.basis.z.dot(delta.normalized())<.902: continue
        var screen := camera.unproject_position(p)
        if not get_viewport().get_visible_rect().has_point(screen): continue
        nearest = distance
        focus = id
    return focus


func _drag(delta: Vector2):
    # La misma fracción de la pantalla produce el mismo giro con cualquier DPI.
    var size := get_viewport().get_visible_rect().size
    var displacement := delta / maxf(1,minf(size.x,size.y))
    travel += displacement.length()*720.0
    yaw -= displacement.x*2.36
    pitch = clampf(pitch-displacement.y*2.36,-1.16,.98)


func handle(event: InputEvent):
    if frozen or not actor.is_empty() or event.device == InputEvent.DEVICE_ID_EMULATION:
        return
    if event is InputEventKey:
        if event.echo: return
        if event.pressed:
            keys[event.keycode] = true
            match event.keycode:
                KEY_E, KEY_ENTER, KEY_SPACE: talk(_focus())
                KEY_HOME: reset()
                KEY_ESCAPE, KEY_M: talk(EXIT)
        else:
            keys.erase(event.keycode)
    elif event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
        dragging = event.pressed
        if dragging:
            travel = 0
        elif travel < 6.0:
            talk(pick(event.position))
    elif event is InputEventMouseMotion:
        hover = event.position
        if dragging: _drag(event.relative)
    elif event is InputEventScreenTouch:
        if event.pressed and touch_id < 0:
            touch_id = event.index
            travel = 0
        elif not event.pressed and touch_id == event.index:
            touch_id = -1
            if travel < 10: talk(pick(event.position))
    elif event is InputEventScreenDrag and touch_id == event.index:
        _drag(event.relative)


func command(action, arg):
    match action:
        "talk": talk(arg,false)
        "answer":
            if actor: floorplan.actors[actor].respond(float(arg))
        "dismiss": dismiss()
        "release": release()
        "reset": reset()
        "stick":
            var pair = JSON.parse_string(arg)
            if pair is Array and pair.size()==2: stick = Vector2(pair[0],pair[1]).limit_length()
        "pause":
            release()
            frozen = arg == "on"
            report_in = 0.
