extends Node3D
## Herramientas para colocar piezas en el marco local de cada mueble.
## Una llamada de dibujo por combinación de geometría y material.

const OAK := "854627"
const NUT := "542b20"
const EDGE := "331c17"
const GOLD := "cf9952"
const BLACK := "16181a"
const LEATHER := "512621"
const PAPER := "f8e2b5"
const FELT := "194939"
const BOOKS := ["863e28","603127","354745","9b7649","364939","784436","842928","293239"]
const SERIF = preload("res://interior/LiberationSerif-Regular.ttf")
const SURFACES = preload("res://interior/materials.png")
var frame := Transform3D.IDENTITY
var batches := {}
var rng := RandomNumberGenerator.new()
var obstacles: Array[Rect2] = []
var airborne: ShaderMaterial
var fixtures: Array[Array] = []


func at(x,y,z,angle := 0.0):
    return Transform3D(Basis(Vector3.UP,angle),Vector3(x,y,z))


func collision(x,z,w,d):
    var middle: Vector3 = frame * Vector3(x,0,z)
    var extent: Vector3 = frame.basis.x.abs()*w+frame.basis.z.abs()*d
    var size := Vector2(extent.x,extent.z)
    obstacles.append(Rect2(Vector2(middle.x,middle.z)-size*.5,size))


func piece(kind: String, origin: Vector3, size: Vector3, tint, axes := Basis.IDENTITY):
    if not batches.has(kind):
        batches[kind] = []
    var xform := frame * Transform3D(axes * Basis.from_scale(size),origin)
    batches[kind].append([xform,Color(tint)])


func panel(x,y,z,w,h,d,color,kind := "wood",yaw := 0.0):
    piece(kind,Vector3(x,y,z),Vector3(w,h,d),color,Basis(Vector3.UP,yaw))


func box(x,y,z,w,h,d,color,yaw := 0.0):
    panel(x,y,z,w,h,d,color,"box",yaw)


func ball(x,y,z,w,h,d,color,kind := "ball"):
    piece(kind,Vector3(x,y,z),Vector3(w,h,d),color)


func rod(start: Vector3, end: Vector3, radius, color,kind := "tube"):
    var delta := end-start
    if delta.length_squared() < .0000001:
        return
    piece(kind,(start+end)*.5,Vector3(radius,delta.length(),radius),color,
          Basis(Quaternion(Vector3.UP,delta.normalized())))


func brass(x,y,z,r,h,color := GOLD):
    rod(Vector3(x,y-h*.5,z),Vector3(x,y+h*.5,z),r,color,"brass")


func shade(x,y,z,w,d,ink := "120c09b5"):
    piece("shade",Vector3(x,y,z),Vector3(w,1,d),ink)


func halo(x,y,z,diameter,ink := "ffcc728a"):
    piece("halo",Vector3(x,y,z),Vector3(diameter,diameter,1),ink)


func document(id: int, where: Vector3, width: float, axes: Basis):
    var tile := Color((id%3+.5)/3.,(.5+floorf(id/3.))*.5,1.)
    piece("archive",where,Vector3(width,width*1.25,1),tile,axes)


func inscription(title: String, x, y, z, size, color := PAPER, angle := 0.0):
    var label := Label3D.new()
    label.text = title
    label.font = SERIF
    label.font_size = 70
    label.pixel_size = size/70.0
    label.outline_size = 0
    label.modulate = Color(color)
    label.shaded = true
    label.double_sided = false
    label.alpha_cut = Label3D.ALPHA_CUT_DISCARD
    label.alpha_scissor_threshold = .37
    label.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    label.transform = frame * at(x,y,z,angle)
    label.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
    add_child(label)
    return label


func bulb(x,y,z,energy,radius):
    # La posición forma parte del decorado. El volumen de luz correspondiente
    # se prepara fuera del juego con tools/bake_light.gd.
    fixtures.append([frame * Vector3(x,y,z),energy,radius])


func _material(kind: String) -> Material:
    if kind in ["wood","shade","wall","ceiling","dust","halo","books","archive","sky",
                "leather","plush","globe","glass"]:
        var shader := ShaderMaterial.new()
        match kind:
            "globe","glass":
                shader.shader = preload("res://interior/opal.gdshader")
                shader.set_shader_parameter("green",kind=="glass")
            "sky":
                shader.shader = preload("res://interior/glazing.gdshader")
                shader.set_shader_parameter("panorama",preload("res://interior/city.png"))
            "books","archive":
                shader.shader = preload("res://interior/print.gdshader")
                var atlas := preload("res://interior/books.png") if kind=="books" else preload("res://interior/archive.png")
                shader.set_shader_parameter("atlas",atlas)
                shader.set_shader_parameter("library",kind=="books")
            "wood":
                shader.shader = preload("res://interior/wood.gdshader")
            "leather","plush":
                shader.shader = preload("res://interior/hide.gdshader")
                shader.set_shader_parameter("velvet",kind=="plush")
            "shade": shader.shader = preload("res://interior/shade.gdshader")
            "wall","ceiling":
                shader.shader = preload("res://interior/paper.gdshader")
                shader.set_shader_parameter("ceiling",kind=="ceiling")
            "dust","halo":
                shader.shader = preload("res://interior/air.gdshader")
                if kind=="dust":
                    airborne = shader
                    airborne.set_shader_parameter("dust",true)
        if kind in ["wood","wall","ceiling","leather","plush","sky"]:
            shader.set_shader_parameter("surfaces",SURFACES)
        return shader
    var material := StandardMaterial3D.new()
    material.vertex_color_use_as_albedo = true
    material.vertex_color_is_srgb = true
    material.roughness = .78
    match kind:
        "glow","opal":
            material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        "leaf":
            material.cull_mode = BaseMaterial3D.CULL_DISABLED
            material.roughness = .57
        "brass","ring","metal","knob":
            material.roughness = .28
            material.metallic = .46
        "floor":
            material.albedo_texture = preload("res://interior/herringbone_parquet.jpg")
            material.uv1_scale = Vector3(3.4,2.75,1)
            material.roughness = .44
            material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
        "rug":
            material.albedo_texture = preload("res://interior/DP220794.jpg")
            material.uv1_scale = Vector3(.883,.91,1)
            material.uv1_offset = Vector3(.068,.049,0)
            material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
        "box":
            material.roughness = .82
    return material


func _frond() -> ArrayMesh:
    # Nervio elevado y punta caída. Seis caras en lugar de un elipsoide.
    var mesh := SurfaceTool.new()
    mesh.begin(Mesh.PRIMITIVE_TRIANGLES)
    for v in [Vector3(-.5,-.04,0),Vector3(-.19,.13,-.46),Vector3(-.19,.30,0),
              Vector3(-.19,.13,.46),Vector3(.27,.09,-.32),Vector3(.27,.09,.32),
              Vector3(.5,-.49,0)]:
        mesh.add_vertex(v)
    for i in [0,1,2,0,2,3,1,4,2,2,5,3,4,6,2,2,6,5]:
        mesh.add_index(i)
    mesh.generate_normals()
    return mesh.commit()


func _lampshade(bank: bool) -> ArrayMesh:
    # Perfiles torneados del globo de opalina y del cristal verde de escritorio.
    var section := [[.11,-.5],[.21,-.46],[.36,-.36],[.466,-.24],[.495,-.16],
        [.494,-.095],[.47,-.047],[.43,.003],[.39,.24],[.32,.363],[.18,.44],[.14,.5]]
    if bank:
        section = [[.485,-.50],[.50,-.44],[.49,-.37],[.482,-.32],[.481,.12],
            [.467,.27],[.425,.397],[.359,.479],[.0,.50]]
    var mesh := SurfaceTool.new()
    mesh.begin(Mesh.PRIMITIVE_TRIANGLES)
    const STEPS := 32
    for j in section.size():
        for i in STEPS+1:
            var a := TAU*i/STEPS
            var wave := Vector2(sin(a),cos(a))
            if bank:
                wave = Vector2(signf(wave.x)*pow(absf(wave.x),.47),
                               signf(wave.y)*pow(absf(wave.y),.68))
            wave *= section[j][0]
            mesh.add_vertex(Vector3(wave.x,section[j][1],wave.y))
            if i and j:
                var n := j*(STEPS+1)+i
                for index in [n-STEPS-2,n,n-STEPS-1,n-STEPS-2,n-1,n]:
                    mesh.add_index(index)
    mesh.generate_normals()
    return mesh.commit()


func _primitive(kind: String) -> Mesh:
    match kind:
        "halo","dust","archive","books","sky":
            return QuadMesh.new()
        "leaf":
            return _frond()
        "glass","globe":
            return _lampshade(kind=="glass")
        "floor","rug","shade":
            var plane := PlaneMesh.new()
            plane.size = Vector2.ONE
            return plane
        "tube","brass","stem","turned":
            var cyl := CylinderMesh.new()
            cyl.top_radius = 1
            cyl.bottom_radius = 1
            cyl.height = 1
            cyl.rings = 0
            cyl.radial_segments = {"stem":3,"brass":8,"turned":40}.get(kind,16)
            return cyl
        "ball","knob","opal":
            var sphere := SphereMesh.new()
            sphere.radial_segments = {"ball":10,"knob":6}.get(kind,18)
            sphere.rings = {"ball":5,"knob":3}.get(kind,9)
            return sphere
        "ring":
            var ring := TorusMesh.new()
            ring.inner_radius = .92
            ring.outer_radius = 1
            ring.rings = 32
            ring.ring_segments = 6
            return ring
    return BoxMesh.new()


func bake():
    for kind in batches:
        var batch := MultiMesh.new()
        var mesh := _primitive(kind)
        if mesh is ArrayMesh:
            mesh.surface_set_material(0,_material(kind))
        else:
            mesh.material = _material(kind)
        batch.transform_format = MultiMesh.TRANSFORM_3D
        batch.use_colors = true
        batch.mesh = mesh
        batch.instance_count = batches[kind].size()
        for i in batch.instance_count:
            batch.set_instance_transform(i,batches[kind][i][0])
            batch.set_instance_color(i,batches[kind][i][1])
        var model := MultiMeshInstance3D.new()
        model.multimesh = batch
        if kind in ["shade","glow","sky","opal","rug","floor","leaf","stem","knob","dust",
                    "halo","books","archive","brass","ring","metal","glass","globe"]:
            model.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        add_child(model)
    batches.clear()
