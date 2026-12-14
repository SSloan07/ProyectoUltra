extends SceneTree
## Compila el reparto de fondo con el simplificador del editor de Godot.
## No se ejecuta en el navegador. Conserva coordenadas UV, pesos y esqueleto.
## godot --headless --path godot --script ../tools/bake_distance.gd

const BUDGET := {"hands":2350, "suit":3100, "boots":320, "eyes":170, "hat":250,
    "face":1700, "blouse":1400, "hose":260, "brows":100}


func _initialize():
    for model in 10:
        var mesh := ArrayMesh.new()
        var detail := ImporterMesh.new()
        for part in ["body","face"]:
            var source: ArrayMesh = load("res://cast/%s%d.res" % [part,model])
            for i in source.get_surface_count():
                var tag := source.surface_get_name(i) if part=="body" else "face"
                var arrays := source.surface_get_arrays(i)
                if tag.begins_with("short") or tag.begins_with("bob") or tag.begins_with("afro"):
                    # Evita releer la malla desde la GPU para ajustar la gorra al entrar.
                    var eye: Vector3 = source.get_meta("joints")[16]
                    var crown := 0.
                    for point in arrays[Mesh.ARRAY_VERTEX]:
                        crown = maxf(crown,point.y-eye.y)
                    mesh.set_meta("crown",crown)
                detail.add_surface(Mesh.PRIMITIVE_TRIANGLES,arrays,[],{},null,tag)
        detail.generate_lods(60.,25.,[])
        var total := 0
        for i in detail.get_surface_count():
            var tag := detail.get_surface_name(i)
            var arrays := detail.get_surface_arrays(i)
            var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
            for j in detail.get_surface_lod_count(i):
                if indices.size() <= BUDGET.get(tag,4000)*3:
                    break
                indices = detail.get_surface_lod_indices(i,j)
            total += indices.size()/3
            mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES,_compact(arrays,indices))
            mesh.surface_set_name(i,tag)
        print("Modelo %d · %d triángulos" % [model,total])
        var target := "res://cast/far%d.res" % model
        if ResourceSaver.save(mesh,target,ResourceSaver.FLAG_COMPRESS)!=OK:
            push_error("Error al guardar "+target)
            quit(1)
            return
    quit()


func _compact(source: Array, indices: PackedInt32Array) -> Array:
    # Un índice simplificado no basta en WebGL. Se eliminan también los
    # vértices y pesos sin uso para reducir el trabajo del esqueleto.
    var result := []
    result.resize(Mesh.ARRAY_MAX)
    var remap := {}
    var order := PackedInt32Array()
    for old in indices:
        if not remap.has(old):
            remap[old] = remap.size()
        order.append(remap[old])
    result[Mesh.ARRAY_INDEX] = order
    for attr in [Mesh.ARRAY_VERTEX,Mesh.ARRAY_NORMAL,Mesh.ARRAY_TEX_UV,
                 Mesh.ARRAY_BONES,Mesh.ARRAY_WEIGHTS]:
        var stride := 4 if attr in [Mesh.ARRAY_BONES,Mesh.ARRAY_WEIGHTS] else 1
        var data = source[attr].slice(0,0)
        for old in remap:
            for offset in stride:
                data.append(source[attr][old*stride+offset])
        result[attr] = data
    return result
