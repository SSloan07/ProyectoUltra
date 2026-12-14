extends SceneTree
## Una figura rígida por pose de la maqueta. Las articulaciones y los tonos
## del vestuario se calculan aquí y se guardan en los vértices de la malla.
## godot --headless --path godot --script "$PWD/tools/bake_miniatures.gd"

const Actor := preload("res://actor.gd")
const CAST := [0,1,2,3,4,5,10,3]
const STEP := {"hands":.026,"suit":.062,"blouse":.05,"boots":.043,"hose":.044,
    "eyes":.01,"brows":.009,"face":.02,"hat":.028,"cap":.026}
var images := {}


func _initialize():
    call_deferred("_compile")


func _compile():
    for id in CAST.size():
        var person := Actor.new()
        root.add_child(person)
        person.build("rapido",CAST[id],id<4)
        person.reduced = true
        person.tick(.1,Vector3(0,person.eyes.y,3))
        var figure := _figure(person)
        var bounds := figure.get_aabb()
        if absf(bounds.position.y)>.14 or bounds.size.x>.9 or absf(bounds.end.y-person.eyes.y)>.26:
            push_error("Postura incorrecta en la figura %d" % id)
            quit(1)
            return
        var path := "res://cast/mini%d.res" % id
        if ResourceSaver.save(figure,path,ResourceSaver.FLAG_COMPRESS)!=OK:
            push_error("No se pudo guardar "+path)
            quit(1)
            return
        print("Figura ",id," · ",figure.surface_get_array_index_len(0)/3," triángulos")
        person.free()
    quit()


func _figure(person: Actor) -> ArrayMesh:
    var bones: Array[Transform3D] = []
    var pose := person.skeleton
    var skin := person.body.skin
    for i in skin.get_bind_count():
        var current := pose.get_bone_global_pose(skin.get_bind_bone(i))
        bones.append(pose.transform*current*skin.get_bind_pose(i))
    var result := SurfaceTool.new()
    result.begin(Mesh.PRIMITIVE_TRIANGLES)
    var mesh := person.distant.mesh as ArrayMesh
    var offset := 0
    for i in mesh.get_surface_count():
        var tag := mesh.surface_get_name(i)
        if tag=="hat" and not person.number in Actor.HATS: continue
        offset += _part(result,offset,person,tag,mesh.surface_get_arrays(i),bones)
    if person.number in Actor.CAPS:
        var hat: MeshInstance3D = person.head_accessories.get_child(0)
        var transform := pose.transform*person.head_accessories.transform*hat.transform
        _part(result,offset,person,"cap",hat.mesh.surface_get_arrays(0),[transform])
    return result.commit()


func _color(person: Actor, tag: String, uv: Vector2) -> Color:
    var tone: Color = person.body.mesh.get_meta("tone")
    match tag:
        "eyes": return Color("503832")
        "brows": return Color("53321c")
        "hands": return tone*Color(.88,.79,.73)
        "boots": return Color("211815")
        "hose": return Color("43342e")
        "cap": return Color("55463c")
        "hat": return Color("352921")
    var key: String = person.body.mesh.get_meta("skin") if tag=="face" else tag
    if not images.has(key):
        images[key] = load("res://cast/"+key+".res").get_image()
    var image: Image = images[key]
    var pixel := Vector2i(uv.clamp(Vector2.ZERO,Vector2.ONE)*Vector2(image.get_size()-Vector2i.ONE))
    var sample := image.get_pixelv(pixel)
    match tag:
        "face": return sample
        "suit":
            if sample.r>.48: return Color("e9dbc2")
            var cloth := Color(Actor.SUITS[person.number%Actor.SUITS.size()])
            return cloth*clampf(sample.get_luminance()*5.48,.52,1.42)
        "blouse":
            var cloth := Color(Actor.BLOUSES[person.number%Actor.BLOUSES.size()])
            return cloth*clampf(sample.get_luminance()*2.58,.52,1.42)
    return sample*Color(Actor.HAIR[person.model])


func _part(output: SurfaceTool, offset: int, person: Actor, tag: String, a: Array,
           bones: Array[Transform3D]) -> int:
    var points: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
    var normals: PackedVector3Array = a[Mesh.ARRAY_NORMAL]
    var lookup := {}
    var keys := PackedInt32Array()
    var cells := []
    var spacing: float = STEP.get(tag,.025)
    # Agrupar por prenda conserva la separación entre cuello y camisa,
    # párpados y ojos, incluso cuando ocupan la misma celda.
    for i in points.size():
        var skin: Transform3D
        if bones.size()==1:
            skin = bones[0]
        else:
            var basis := Basis(Vector3.ZERO,Vector3.ZERO,Vector3.ZERO)
            var pivot := Vector3.ZERO
            for j in 4:
                var weight: float = a[Mesh.ARRAY_WEIGHTS][4*i+j]
                if weight==0.: continue
                var joint := bones[a[Mesh.ARRAY_BONES][4*i+j]]
                pivot += joint.origin*weight
                basis.x += joint.basis.x*weight
                basis.y += joint.basis.y*weight
                basis.z += joint.basis.z*weight
            skin = Transform3D(basis,pivot)
        var point := skin*points[i]
        var key := Vector3i((point/spacing).round())
        if not lookup.has(key):
            lookup[key] = cells.size()
            cells.append([Vector3.ZERO,Vector3.ZERO,Color(0,0,0,0),0])
        var index: int = lookup[key]
        keys.append(index)
        var cell: Array = cells[index]
        cell[0] += point
        cell[1] += skin.basis*normals[i]
        cell[2] += _color(person,tag,a[Mesh.ARRAY_TEX_UV][i])
        cell[3] += 1
    for cell in cells:
        var color: Color = cell[2]/float(cell[3])
        color.a = 1.
        output.set_color(color)
        var normal: Vector3 = cell[1]
        output.set_normal(normal.normalized() if normal.length_squared()>.0001 else Vector3.UP)
        output.add_vertex(cell[0]/cell[3])
    var indices: PackedInt32Array = a[Mesh.ARRAY_INDEX]
    var seen := {}
    for i in range(0,indices.size(),3):
        var triangle := Vector3i(keys[indices[i]],keys[indices[i+1]],keys[indices[i+2]])
        if triangle.x==triangle.y or triangle.y==triangle.z or triangle.x==triangle.z: continue
        if seen.has(triangle): continue
        seen[triangle] = true
        for j in 3: output.add_index(offset+triangle[j])
    return cells.size()
