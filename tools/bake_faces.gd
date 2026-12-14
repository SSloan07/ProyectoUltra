extends SceneTree
## Luz accesible desde cada vértice. El pelo, las órbitas y el cuello
## proyectan sombra sobre la piel incluso cuando se omiten las sombras en pantalla.
## Se usa solo al preparar los modelos, sin consultas físicas en WebGL.
## godot --headless --path godot --script "$PWD/tools/bake_faces.gd"

const SAMPLES := 144
const REACH := .114
var directions := PackedVector3Array()
var ray := PhysicsRayQueryParameters3D.new()


func _initialize():
    call_deferred("_bake")


func _bake():
    # Esfera de Fibonacci, la misma para todos los vértices y expresiones.
    for i in SAMPLES:
        var angle := 2.399963*i
        var y := 1.-2.*(float(i)+.5)/SAMPLES
        var radius := sqrt(1.-y*y)
        directions.append(Vector3(cos(angle)*radius,y,sin(angle)*radius))
    ray.hit_back_faces = true
    for model in 10:
        var source := load("res://cast/face%d.res" % model) as ArrayMesh
        var coat := load("res://cast/body%d.res" % model) as ArrayMesh
        var wall := _occluder(source,coat)
        root.add_child(wall)
        await physics_frame
        var world := wall.get_world_3d().direct_space_state
        var a := source.surface_get_arrays(0)
        var samples := PackedFloat32Array()
        var points: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
        for i in points.size():
            var light := _exposure(world,points[i],a[Mesh.ARRAY_NORMAL][i])
            samples.append(light)
        wall.free()
        var shadow := _bake_map(a,samples)
        var texture := ImageTexture.create_from_image(shadow)
        var path := "res://cast/shade%d.res" % model
        if ResourceSaver.save(texture,path,ResourceSaver.FLAG_COMPRESS)!=OK:
            push_error("No se pudo guardar "+path)
            quit(1)
            return
        print("Retrato ",model," · ",samples.size()," vértices")
    quit()


func _occluder(face: ArrayMesh, coat: ArrayMesh) -> StaticBody3D:
    var hull := face.get_faces()
    for i in coat.get_surface_count():
        # Los sombreros son opcionales. Las cejas usan un recorte de transparencia.
        var tag := coat.surface_get_name(i)
        if tag in ["hat","brows","boots","hose","hands"]: continue
        var a := coat.surface_get_arrays(i)
        var points: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
        for index in a[Mesh.ARRAY_INDEX]: hull.append(points[index])
    var wall := StaticBody3D.new()
    var shape := CollisionShape3D.new()
    var solid := ConcavePolygonShape3D.new()
    solid.backface_collision = true
    solid.set_faces(hull)
    shape.shape = solid
    wall.add_child(shape)
    return wall


func _exposure(world: PhysicsDirectSpaceState3D, p: Vector3, normal: Vector3) -> float:
    ray.from = p+normal*.00055
    var lit := 0.
    var total := 0.
    for dir in directions:
        var weight := normal.dot(dir)
        if weight<=0.: continue
        weight *= 1.+.62*dir.y
        total += weight
        ray.to = ray.from+dir*REACH
        var hit := world.intersect_ray(ray)
        if hit.is_empty():
            lit += weight
        else:
            lit += weight*smoothstep(.0,REACH,ray.from.distance_to(hit.position))
    return lit/maxf(total,.001)


func _bake_map(a: Array, samples: PackedFloat32Array) -> Image:
    # La mitad de resolución de la piel. Interpolar cada triángulo en el
    # espacio UV permite usar el mismo mapa con las dos mallas y los gestos.
    var size := Vector2(174,512)
    var map := Image.create(int(size.x),int(size.y),false,Image.FORMAT_L8)
    map.fill(Color.WHITE)
    var uv: PackedVector2Array = a[Mesh.ARRAY_TEX_UV]
    var indices: PackedInt32Array = a[Mesh.ARRAY_INDEX]
    for t in range(0,indices.size(),3):
        var i := indices[t]
        var j := indices[t+1]
        var k := indices[t+2]
        var v := uv[i]*size-Vector2(.5,.5)
        var w := uv[j]*size-Vector2(.5,.5)
        var u := uv[k]*size-Vector2(.5,.5)
        var frame := Transform2D(w-v,u-v,v)
        if absf(frame.determinant())<.000001: continue
        var interp := frame.affine_inverse()
        var lo := v.min(w).min(u).ceil().max(Vector2.ZERO)
        var hi := v.max(w).max(u).floor().min(size-Vector2.ONE)
        for y in range(int(lo.y),int(hi.y)+1):
            for x in range(int(lo.x),int(hi.x)+1):
                var b := interp*Vector2(x,y)
                if b.x<0. or b.y<0. or b.x+b.y>1.: continue
                var factor := samples[i]*(1.-b.x-b.y)+samples[j]*b.x+samples[k]*b.y
                map.set_pixel(x,y,Color(factor,factor,factor))
    return map
