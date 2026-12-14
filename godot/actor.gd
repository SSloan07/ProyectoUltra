extends Node3D
## Un papel del registro de Ultra y su intérprete, en metros y mirando hacia +Z.
## Los movimientos del ambiente no representan trabajo real. Solo "active"
## procede del coordinador y puede encender el indicador del puesto.

const PARENTS := [-1,0,1,2,1,4,5,0,7,8,1,10,11,0,13,14]
const MODELS := [0,1,2,3,6,5,8,7,4,9,6,3,0,1,8,7,4,9,2,5,6,1,0,3,8,9,2,5,4,7,8,1,0,6]
const SUITS := ["342e2b","243139","263235","352922","434239","292626","44342b"]
const BLOUSES := ["6f5048","d5b593","67776b","82675d","c29e74","6e3030","416168"]
const HAIR := ["ffe8cf","ba956c","dfc4af","e8d3b9","bf987c","624c3c","f5e5ce","897467","ffa869","e6bc9e"]
const HATS := [4,8,14,24,28,33]
const CAPS := [0,10,16,18,22,26,30]
const IRIS := ["61412c","523827","896447","735637","473228","42565c","857251"]
const WOOL = preload("res://interior/materials.png")
const GLASSES := [0,3,5,8,11,13,17,20,22,25,30,32]
const COVERS := {"planificacion":"PLANES", "analisis":"INFORMES", "diseno":"PLANOS",
    "implementacion":"TALLER", "pruebas":"PRUEBAS", "mantenimiento":"ARCHIVO", "director":"ACTAS"}

var role: String
var active := false
var seated := false
var number: int
var model: int
var joints: PackedVector3Array
var skeleton := Skeleton3D.new()
var body := MeshInstance3D.new()
var face := MeshInstance3D.new()
var distant := MeshInstance3D.new()
var aim := Vector2.ZERO
var timer := 0.0
var next_blink := 0.0
var talking := 0.0
var engaged := false
var focus := 0.0
var reduced := false
var hip_drop := 0.0
var eyes: Vector3
var head_accessories: Node3D
var ledger: Node3D
var mood := 0.0
var cornea := ShaderMaterial.new()


func _map(key: String, tint := Color.WHITE) -> StandardMaterial3D:
    var m := StandardMaterial3D.new()
    m.albedo_color = tint
    if not key.is_empty():
        m.albedo_texture = load("res://cast/" + key + ".res")
    m.roughness = .81
    m.metallic_specular = .25
    m.cull_mode = BaseMaterial3D.CULL_DISABLED
    return m


func _outfit():
    var skin := ShaderMaterial.new()
    skin.shader = preload("res://interior/complexion.gdshader")
    skin.set_shader_parameter("skin",load("res://cast/"+body.mesh.get_meta("skin")+".res"))
    skin.set_shader_parameter("occlusion_map",load("res://cast/shade%d.res" % model))
    skin.set_shader_parameter("surfaces",WOOL)
    skin.set_shader_parameter("maturity",1. if model in [0,5] else .38)
    skin.set_shader_parameter("whiskers",[.455,.238,.116,.305,.53][number%5])
    skin.set_shader_parameter("makeup",model%2==1)
    skin.set_shader_parameter("variation",number*.213)
    skin.set_shader_parameter("brim",number in CAPS or number in HATS)
    skin.set_shader_parameter("spectacles",number in GLASSES)
    face.material_override = skin
    for i in body.mesh.get_surface_count():
        var tag: String = body.mesh.surface_get_name(i)
        var material
        match tag:
            "hands":
                var tone: Color = body.mesh.get_meta("tone")
                material = _map("",tone*Color(.81,.725,.654))
                material.emission_enabled = true
                material.emission = tone*Color(.132,.089,.078)
            "hose": material = _map("", Color("47342e"))
            "boots": material = _map("shoes" if model % 2 else "boots",Color("bda58e"))
            "eyes":
                var shade: String = ["eyes","eyes","hazel","hazel","eyes","grey","hazel"][number%7]
                cornea.shader = preload("res://interior/cornea.gdshader")
                cornea.set_shader_parameter("eye_map",load("res://cast/"+shade+".res"))
                cornea.set_shader_parameter("iris",Color(IRIS[number%IRIS.size()]))
                material = cornea
            "hat":
                material = _map(tag if number in HATS else "",Color("8a7963"))
                if not number in HATS:
                    material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
                    material.albedo_color.a = 0
            "suit", "blouse":
                material = ShaderMaterial.new()
                material.shader = preload("res://interior/cloth.gdshader")
                material.set_shader_parameter("surfaces",WOOL)
                material.set_shader_parameter("weave",load("res://cast/" + tag + ".res"))
                var colors: Array = BLOUSES if tag=="blouse" else SUITS
                material.set_shader_parameter("fabric",Color(colors[number%colors.size()]))
                material.set_shader_parameter("blouse",tag=="blouse")
                material.set_shader_parameter("pinstripe",number%3==0)
            _:
                var pigment := Color(HAIR[model])
                if number%4==1: pigment = pigment.lerp(Color("704736"),.41)
                if number in [11,19,24,32]: pigment = pigment.lerp(Color("e1d3bc"),.63)
                var hair_map := "brows_f" if tag=="brows" and model%2 else tag
                material = ShaderMaterial.new()
                material.shader = preload("res://interior/hair.gdshader")
                material.set_shader_parameter("locks",load("res://cast/"+hair_map+".res"))
                material.set_shader_parameter("tint",pigment)
                material.set_shader_parameter("skin",body.mesh.get_meta("tone"))
                material.set_shader_parameter("brow",tag=="brows")
        body.set_surface_override_material(i, material)
        distant.set_surface_override_material(i,material)
    distant.set_surface_override_material(body.mesh.get_surface_count(),skin)


func build(id: String, appearance: int, chair: bool):
    role = id
    number = appearance
    model = MODELS[number]
    seated = chair
    timer = number * 2.107
    next_blink = timer + 1.3 + fmod(timer,3.41)
    mood = fmod(number * 5.253,TAU)
    body.mesh = load("res://cast/body%d.res" % model)
    face.mesh = load("res://cast/face%d.res" % model)
    distant.mesh = load("res://cast/far%d.res" % model)
    joints = body.mesh.get_meta("joints")
    _outfit()
    add_child(skeleton)
    for i in PARENTS.size():
        skeleton.add_bone("joint%d" % i)
        var parent: int = PARENTS[i]
        var joint := joints[i]
        if parent >= 0:
            skeleton.set_bone_parent(i,parent)
            joint -= joints[parent]
        skeleton.set_bone_rest(i,Transform3D(Basis.IDENTITY,joint))
    skeleton.reset_bone_poses()
    var skin := skeleton.create_skin_from_rest_transforms()
    for node in [face,body,distant]:
        skeleton.add_child(node)
        node.skeleton = NodePath("..")
        node.skin = skin
        node.extra_cull_margin = .6
    hip_drop = joints[0].y - .545 if seated else -.014
    skeleton.position.y = -hip_drop
    eyes = (joints[16]+joints[17]) * .5 - Vector3.UP*hip_drop
    head_accessories = Node3D.new()
    skeleton.add_child(head_accessories)
    if number in GLASSES:
        _glasses()
    if number in CAPS:
        var crown: float = distant.mesh.get_meta("crown",.128)
        var cap := preload("res://tailor.gd").cap(number,crown)
        cap.position = (joints[16]+joints[17])*.5-joints[3]
        head_accessories.add_child(cap)
    if model%2:
        _earrings()
    _join_accessories(head_accessories)
    if not seated and role!="rapido":
        _ledger()
        _join_accessories(ledger)
    for i in 2:
        _legs(i)
    tick(0,Vector3(0,eyes.y,3))


func _join_accessories(node: Node3D):
    # Una sola superficie por material en cada accesorio rígido. La raíz se
    # sigue moviendo con la muñeca o la cabeza y las letras conservan su fuente.
    var groups := {}
    for part in node.get_children():
        if not part is MeshInstance3D or not part.mesh is PrimitiveMesh: continue
        var material: Material = part.mesh.material
        if not groups.has(material):
            var tool := SurfaceTool.new()
            tool.begin(Mesh.PRIMITIVE_TRIANGLES)
            tool.set_material(material)
            groups[material] = tool
        groups[material].append_from(part.mesh,0,part.transform)
        part.free()
    if groups.is_empty(): return
    var mesh := ArrayMesh.new()
    for tool in groups.values():
        tool.commit(mesh)
    var accessory := MeshInstance3D.new()
    accessory.mesh = mesh
    accessory.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    node.add_child(accessory)


func _ledger():
    # El libro sigue la muñeca izquierda. La otra mano queda libre para gesticular.
    ledger = Node3D.new()
    skeleton.add_child(ledger)
    var calfskin := ShaderMaterial.new()
    calfskin.shader = preload("res://interior/hide.gdshader")
    calfskin.set_shader_parameter("surfaces",WOOL)
    calfskin.set_shader_parameter("tint",Color("783729") if number%3 else Color("295346"))
    var trim := _map("",Color("dcaa56"))
    trim.metallic = .43
    trim.roughness = .32
    var leaves := _map("",Color("ead2a2"))
    for part in [
        [Vector3.ZERO, Vector3(.244,.326,.032),leaves],
        [Vector3(-.126,0,0), Vector3(.017,.337,.047),calfskin],
        [Vector3(0,0,.019), Vector3(.257,.337,.007),calfskin],
        [Vector3(0,0,-.019), Vector3(.257,.337,.007),calfskin],
        [Vector3(.001,0,.023), Vector3(.234,.314,.001),trim],
        [Vector3(.001,0,.024), Vector3(.229,.309,.001),calfskin],
        [Vector3(0,.104,.025), Vector3(.111,.033,.003),trim],
        [Vector3(0,.104,.027), Vector3(.094,.021,.002),leaves]
    ]:
        var piece := MeshInstance3D.new()
        var box := BoxMesh.new()
        box.size = part[1]
        box.material = part[2]
        piece.mesh = box
        piece.position = part[0]
        ledger.add_child(piece)
    var label := Label3D.new()
    label.position = Vector3(0,.104,.029)
    label.text = COVERS.get(role,"ACTAS")
    label.font = preload("res://interior/LiberationSerif-Regular.ttf")
    label.font_size = 54
    label.pixel_size = .014/54.0
    label.outline_size = 0
    label.modulate = Color("39291d")
    label.double_sided = false
    ledger.add_child(label)


func _earrings():
    var pearl := _map("",Color("e1cda7") if number%3 else Color("557870"))
    pearl.roughness = .22
    var brass := _map("",Color("c29153"))
    brass.metallic = .52
    for side in [-1,1]:
        var ear := (joints[16]+joints[17])*.5-joints[3]
        ear += Vector3(side*.073,-.038,-.051)
        _wire(ear,ear+Vector3.DOWN*.017,brass)
        var pendant := MeshInstance3D.new()
        var bead := SphereMesh.new()
        bead.radial_segments = 10
        bead.rings = 5
        bead.radius = .0048
        bead.height = .014
        bead.material = pearl
        pendant.mesh = bead
        pendant.position = ear+Vector3.DOWN*.02
        pendant.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        head_accessories.add_child(pendant)


func _glasses():
    var gold := _map("",Color("b18a4d") if number%3 else Color("765139"))
    gold.metallic = .53
    gold.roughness = .28
    var glass := ShaderMaterial.new()
    glass.shader = preload("res://interior/spectacles.gdshader")
    for side in 2:
        var center := joints[16+side]-joints[3]+Vector3(0,.001,.034)
        var ring := MeshInstance3D.new()
        var mesh := TorusMesh.new()
        mesh.inner_radius = .020
        mesh.outer_radius = .022
        mesh.rings = 32
        mesh.ring_segments = 6
        mesh.material = gold
        ring.mesh = mesh
        ring.rotation.x = PI*.5
        ring.position = center
        head_accessories.add_child(ring)
        var lens := MeshInstance3D.new()
        var quad := QuadMesh.new()
        quad.size = Vector2(.04,.04)
        quad.material = glass
        lens.mesh = quad
        lens.position = center
        head_accessories.add_child(lens)
        var sign_x := 1 if side == 0 else -1
        _wire(center + Vector3(.021*sign_x,.004,0),
              Vector3(.076*sign_x,center.y-.002,.002),gold)
        _wire(center + Vector3(-.020*sign_x,.005,0),
              Vector3(0,center.y+.009,center.z+.006),gold)


func _wire(a: Vector3,b: Vector3,m: Material):
    var node := MeshInstance3D.new()
    var bar := CylinderMesh.new()
    bar.top_radius = .001
    bar.bottom_radius = .001
    bar.height = a.distance_to(b)
    bar.radial_segments = 6
    bar.material = m
    node.mesh = bar
    node.quaternion = Quaternion(Vector3.UP,(a-b).normalized())
    node.position = (a+b)*.5
    head_accessories.add_child(node)


func _point(bone: int, child: int, direction: Vector3, parent := Quaternion.IDENTITY) -> Quaternion:
    var delta := joints[child] - joints[bone]
    var align := Quaternion(delta.normalized(),direction.normalized()).normalized()
    skeleton.set_bone_pose_rotation(bone,(parent.inverse()*align).normalized())
    return align


func _legs(side: int):
    var base := 7 + 6*side
    var sign_x := 1.0 if side == 0 else -1.0
    var step := .065 if side == number%2 else -.033
    var thigh := Vector3(sign_x*.014,-.44,step) if not seated else Vector3(sign_x*.031,-.018,.42)
    var calf := Vector3(sign_x*.009,-.43,-step) if not seated else Vector3(sign_x*.008,-.45,step)
    var upper := _point(base,base+1,thigh)
    var lower := _point(base+1,base+2,calf,upper)
    skeleton.set_bone_pose_rotation(base+2,lower.inverse())


func _arm(side: int, spine: Quaternion, gesture: float):
    var base := 4 + 6*side
    var sign_x := 1.0 if side == 0 else -1.0
    var beat := sin(timer*3.2+side*PI) if not reduced else 0.0
    var holding := gesture if side == 1 else 0.0
    var upper := Vector3(.048*sign_x,-.30,-.023+.09*holding)
    var lower := Vector3(.009*sign_x,-.25,.091+.012*beat)
    var hand := Vector3(-.014*sign_x,-.15,.022)
    if seated:
        upper = Vector3(.028*sign_x,-.282,.115+.02*holding)
        lower = Vector3(-.071*sign_x,.025+.007*beat,.254)
        hand = Vector3(-.04*sign_x,-.035+.006*beat,.134)
    elif side == 0 and ledger:
        upper = Vector3(.058,-.266,.065)
        lower = Vector3(-.123,.011+.008*beat,.191)
        hand = Vector3(-.161,.014,-.009)
    if holding > 0:
        lower = lower.lerp(Vector3(-.095*sign_x,.102+.025*beat,.212),holding)
        hand = hand.lerp(Vector3(-.054*sign_x,.015+.03*beat,.12),holding)
    var a := _point(base,base+1,upper,spine)
    var b := _point(base+1,base+2,lower,a)
    _point(base+2,19+side,hand,b)


func respond(duration: float):
    talking = clampf(duration,.5,5.4)


func tick(dt: float, viewer: Vector3):
    var line := to_local(viewer)-eyes
    # Histéresis para no cambiar de malla en cada paso cerca del umbral.
    var close := engaged or line.length_squared() < (6.25 if face.visible else 4.84)
    face.visible = close
    body.visible = close
    distant.visible = not close
    timer += dt
    if next_blink < timer:
        next_blink = timer + 2.9 + 1.5 * sin(3.1*timer + mood)
    var movement := 0.0 if reduced else 1.0
    focus = lerpf(focus,float(engaged),1.0-exp(-dt*6)) if not reduced else float(engaged)
    var blink := maxf(0,1-abs(next_blink-timer-.095)/.085)
    talking = maxf(0,talking-dt)
    var speak := minf(1.0,talking*4.0)*focus*movement
    var voice := .5+.27*sin(timer*24.0)+.18*sin(timer*15.0)
    var speech := voice*speak*.23
    if close:
        face.set_blend_shape_value(0,blink*movement)
        face.set_blend_shape_value(1,speech)
        face.set_blend_shape_value(2,maxf(0,minf(1.0-blink-speech,.046+.27*focus+.12*speak)))
    var thinking := sin(timer*.79+mood)*movement
    var glancing := Vector2(.15*thinking,.31 if seated else .056+.043*thinking)
    var at := Vector2(clampf(atan2(line.x,line.z),-.83,.83),
        clampf(-atan2(line.y,Vector2(line.x,line.z).length()),-.45,.42))
    var nearby := (1.0-smoothstep(1.05,2.35,line.length())) if line.z>0 else 0.0
    if not seated and line.z>0:
        nearby = maxf(nearby,.79*(1.-smoothstep(3.28,4.85,line.length())))
    # La mirada llega al visitante antes que los hombros y la cabeza.
    # Los ojos completan los últimos grados del giro en una conversación.
    var attention := maxf(focus,nearby)
    var wanted := glancing.lerp(at,attention)
    wanted.x *= 1.-(.41+.094*cos(mood))*focus
    aim = aim.lerp(wanted,1-exp(-dt*6.5)) if not reduced else wanted
    if close:
        var shift := .009*signf(sin(timer*1.21+mood))
        var saccade := smoothstep(.953,.984,cos(timer*1.21+mood))
        var contact := (at-aim).limit_length(.235)*.204*attention
        var gaze := contact+Vector2(shift*saccade,.003*sin(timer*1.91))*movement
        cornea.set_shader_parameter("gaze",gaze+Vector2(0.,-.013))
    var breathe := .009*sin(timer*1.84)*movement
    var lean := .017*sin(.77*timer+mood)*movement
    var spine := Quaternion(Vector3.RIGHT,(.049 if seated else 0.0)*(1-focus)+breathe)
    spine = (Quaternion(Vector3.UP,aim.x*.19)*spine*Quaternion(Vector3.BACK,lean)).normalized()
    var glance := Quaternion(Vector3.UP,aim.x*.32)
    var turn := Quaternion(Vector3.UP,aim.x*.49)
    var nod := Quaternion(Vector3.RIGHT,aim.y+.035*sin(7*timer)*speak)
    var tilt := .034*sin(mood+.8) + .026*thinking + focus*.018*sin(timer*1.47)*movement
    skeleton.set_bone_pose_rotation(1,spine)
    skeleton.set_bone_pose_rotation(2,glance)
    skeleton.set_bone_pose_rotation(3,(turn*nod*Quaternion(Vector3.BACK,tilt)).normalized())
    head_accessories.transform = skeleton.get_bone_global_pose(3)
    for i in 2:
        _arm(i,spine,speak*(.68+.32*sin(timer*2.6)))
    if ledger:
        ledger.position = skeleton.get_bone_global_pose(6).origin+Vector3(-.052,.079,-.054)
        ledger.rotation = Vector3(-.224+breathe,.085,.113+lean)
