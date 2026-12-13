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
var frame := Transform3D.IDENTITY
var batches := {}
var rng := RandomNumberGenerator.new()
var obstacles: Array[Rect2] = []
var airborne: ShaderMaterial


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
    label.transform = frame * at(x,y,z,angle)
    label.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
    add_child(label)
    return label


func bulb(x,y,z,color,energy,radius):
    var light := OmniLight3D.new()
    light.position = frame * Vector3(x,y,z)
    light.light_color = Color(color)
    light.light_energy = energy
    light.omni_range = radius
    light.omni_attenuation = 1.28
    light.light_specular = .56
    add_child(light)
    return light


func _material(kind: String) -> Material:
    if kind in ["wood","shade","wall","dust","halo"]:
        var shader := ShaderMaterial.new()
        match kind:
            "wood":
                shader.shader = preload("res://interior/wood.gdshader")
                shader.set_shader_parameter("veneer",preload("res://interior/oak_veneer_05.jpg"))
            "shade": shader.shader = preload("res://interior/shade.gdshader")
            "wall": shader.shader = preload("res://interior/paper.gdshader")
            "dust","halo":
                shader.shader = preload("res://interior/air.gdshader")
                if kind=="dust":
                    airborne = shader
                    airborne.set_shader_parameter("dust",true)
        return shader
    var material := StandardMaterial3D.new()
    material.vertex_color_use_as_albedo = true
    material.vertex_color_is_srgb = true
    material.roughness = .78
    match kind:
        "glow","opal","sky":
            material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        "brass","ring","metal","knob":
            material.roughness = .28
            material.metallic = .46
        "glass":
            material.roughness = .14
            material.emission_enabled = true
            material.emission = Color("12532d")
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


func _primitive(kind: String) -> PrimitiveMesh:
    match kind:
        "halo","dust":
            return QuadMesh.new()
        "floor","rug","shade":
            var plane := PlaneMesh.new()
            plane.size = Vector2.ONE
            return plane
        "tube","brass","stem":
            var cyl := CylinderMesh.new()
            cyl.top_radius = 1
            cyl.bottom_radius = 1
            cyl.height = 1
            cyl.rings = 0
            cyl.radial_segments = 5 if kind == "stem" else (10 if kind=="brass" else 18)
            return cyl
        "ball","knob","opal","glass","leaf":
            var sphere := SphereMesh.new()
            sphere.radial_segments = {"leaf":5, "knob":8}.get(kind,20)
            sphere.rings = {"leaf":2, "knob":4}.get(kind,10)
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
        if kind in ["shade","glow","sky","opal","rug","floor","leaf","stem","knob","dust","halo"]:
            model.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
        add_child(model)
    batches.clear()
