extends Node3D

const SLUGS = ["planificacion","analisis","diseno","implementacion","pruebas","mantenimiento"]
const TITLES = ["Planificación","Análisis","Diseño","Implementación","Pruebas","Mantenimiento"]
const DEFAULT_YAW = .18
const DEFAULT_PITCH = .85

var camera := Camera3D.new()
var miniature := Node3D.new()
var atelier: Node3D
var visit: Node3D
var centers: Array[Vector3] = []
var marker := Node3D.new()
var bridge
var callback
var selected := -1
var active := -1
var angle := DEFAULT_YAW
var pitch := DEFAULT_PITCH
var zoom := 1.0
var center := Vector3(0,.39,0)
var target := center
var current_zoom := 1.0
var rotating := false
var travel := 0.0
var dirty := true
var touches := {}


func _ready():
    OS.low_processor_usage_mode = true
    for i in 6:
        centers.append(Vector3((i%3-1)*6.96,0,(-1 if i<3 else 1)*2.94))
    add_child(miniature)
    if not OS.has_feature("web"):
        _build_plan()
    camera.projection = Camera3D.PROJECTION_ORTHOGONAL
    camera.keep_aspect = Camera3D.KEEP_WIDTH
    camera.far = 100
    add_child(camera)
    camera.make_current()
    var environment = Environment.new()
    environment.background_mode = Environment.BG_COLOR
    environment.background_color = Color("0c181b")
    environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    environment.ambient_light_color = Color("b5d4e3")
    environment.ambient_light_energy = .42
    camera.environment = environment
    var sun = DirectionalLight3D.new()
    sun.rotation_degrees = Vector3(-40,-56,0)
    sun.light_color = Color("ffe0b6")
    sun.light_energy = .62
    sun.shadow_enabled = true
    sun.shadow_opacity = .85
    sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
    sun.directional_shadow_max_distance = 55
    miniature.add_child(sun)
    miniature.add_child(marker)
    var material = StandardMaterial3D.new()
    material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    material.albedo_color = Color("90e4a8")
    for s in [-1,1]:
        for along in [true,false]:
            var edge = MeshInstance3D.new()
            var mesh = BoxMesh.new()
            mesh.size = Vector3(6.58,.106,.065) if along else Vector3(.065,.106,5.43)
            mesh.material = material
            edge.mesh = mesh
            edge.position = Vector3(0,-.04,2.699*s) if along else Vector3(3.274*s,-.04,0)
            marker.add_child(edge)
    marker.visible = false
    get_viewport().size_changed.connect(_resized)
    if OS.has_feature("web"):
        bridge = JavaScriptBridge.get_interface("office")
        callback = JavaScriptBridge.create_callback(_command)
        _place_camera()
        bridge.ready(callback)
    _place_camera()


func _build_plan():
    # El navegador puede entrar directamente en un despacho. Construir las
    # seis salas en miniatura solo la primera vez que se pide el plano.
    if atelier: return
    atelier = preload("res://atelier.gd").new()
    miniature.add_child(atelier)
    atelier.build(centers)


func _resized():
    dirty = true


func _process(delta):
    if visit: return
    if center.distance_to(target) > .002 or abs(current_zoom - zoom) > .0005:
        var blend = 1-exp(-10*delta)
        center = center.lerp(target,blend)
        current_zoom = lerpf(current_zoom,zoom,blend)
        dirty = true
    if dirty:
        _place_camera()


func _place_camera():
    var view = get_viewport().get_visible_rect().size
    if view.x < 1 or view.y < 1:
        return
    var aspect = view.aspect()
    var c = abs(cos(angle))
    var s = abs(sin(angle))
    var extent = maxf(c*21.8+s*12.9,(sin(pitch)*(s*21.8+c*12.9)+cos(pitch)*3.3)*aspect)
    camera.size = extent*1.105/current_zoom
    var forward = Vector3(sin(angle)*cos(pitch),sin(pitch),cos(angle)*cos(pitch))
    camera.look_at_from_position(center+forward*38.0,center,Vector3.UP)
    camera.v_offset = -camera.size/aspect*.028
    if bridge:
        for i in 6:
            var pt = camera.unproject_position(centers[i]+Vector3(0,2.53,-2.32))/view
            bridge.place(SLUGS[i],TITLES[i],pt.x,pt.y,selected == i)
    dirty = false


func _pick(pos):
    var ray = camera.project_ray_normal(pos)
    var hit = Plane(Vector3.UP,.63).intersects_ray(camera.project_ray_origin(pos),ray)
    if hit == null:
        return
    for i in 6:
        var dist = hit - centers[i]
        if abs(dist.x)<3.25 and abs(dist.z)<2.68:
            _select(i)
            return


func _select(index):
    if index < 0:
        return
    selected = index
    target = centers[index] + Vector3.UP*.84
    zoom = 2.25
    dirty = true
    if bridge:
        bridge.select(SLUGS[index])


func _command(args):
    if args[0] == "visit":
        var settings = JSON.parse_string(args[1])
        if settings is Dictionary and settings.get("id","") in preload("res://visit.gd").ROOMS:
            if not visit:
                rotating = false
                touches.clear()
                miniature.visible = false
                visit = preload("res://visit.gd").new()
                add_child(visit)
            visit.enter(settings,bridge)
        return
    if visit:
        if args[0] == "map":
            visit.free()
            visit = null
            _build_plan()
            miniature.visible = true
            camera.make_current()
            dirty = true
        else:
            visit.command(args[0],args[1] if args.size()>1 else "")
        return
    match args[0]:
        "left": angle -= PI/8
        "right": angle += PI/8
        "in": zoom *= 1.2
        "out": zoom /= 1.2
        "home":
            angle = DEFAULT_YAW
            pitch = DEFAULT_PITCH
            selected = -1
            target = Vector3(0,.39,0)
            zoom = 1.0
            if bridge:
                bridge.select("")
        "select": _select(SLUGS.find(args[1]))
        "active":
            _build_plan()
            active = SLUGS.find(args[1])
            marker.visible = active >= 0
            if marker.visible:
                marker.position = centers[active]
    zoom = clampf(zoom,.83,4.6)
    dirty = true


func _drag(relative):
    travel += relative.length()
    angle -= relative.x*.006
    pitch = clampf(pitch + relative.y*.005,.51,1.44)
    dirty = true


func _unhandled_input(event):
    if visit:
        visit.handle(event)
        return
    if event.device == InputEvent.DEVICE_ID_EMULATION:
        return
    if event is InputEventMouseButton:
        if event.button_index == MOUSE_BUTTON_LEFT:
            rotating = event.pressed
            if rotating:
                travel = 0
            elif travel < 5:
                _pick(event.position)
        elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
            _command(["in"])
        elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
            _command(["out"])
    elif event is InputEventMouseMotion and rotating:
        _drag(event.relative)
    elif event is InputEventScreenTouch:
        if event.pressed:
            touches[event.index] = event.position
            travel = 0 if touches.size() == 1 else 99
        else:
            touches.erase(event.index)
            if touches.is_empty() and travel < 9:
                _pick(event.position)
    elif event is InputEventScreenDrag:
        if touches.size() == 1:
            _drag(event.relative)
        elif touches.size() == 2:
            var pair = touches.keys()
            var old = touches[pair[0]].distance_to(touches[pair[1]])
            touches[event.index] = event.position
            var length = touches[pair[0]].distance_to(touches[pair[1]])
            zoom = clampf(zoom * length/maxf(1,old),.83,4.6)
            dirty = true
        touches[event.index] = event.position
    elif event is InputEventKey and event.pressed:
        match event.keycode:
            KEY_LEFT: _command(["left"])
            KEY_RIGHT: _command(["right"])
            KEY_HOME, KEY_ESCAPE: _command(["home"])
            KEY_PLUS, KEY_EQUAL: _command(["in"])
            KEY_MINUS: _command(["out"])
