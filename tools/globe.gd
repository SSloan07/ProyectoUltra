extends SceneTree
## Uso con el GeoJSON de continentes 1:110m de Natural Earth.

func point(degrees):
    var a := deg_to_rad(float(degrees[0])+29.0)
    var b := deg_to_rad(float(degrees[1]))
    return Vector3(sin(a)*cos(b),sin(b),cos(a)*cos(b))


func _initialize():
    var source = JSON.parse_string(FileAccess.get_file_as_string(OS.get_cmdline_user_args()[0]))
    var lines := PackedVector3Array()
    for land in source.features:
        for shore in land.geometry.coordinates:
            for i in range(1,shore.size()):
                lines.append(point(shore[i-1]))
                lines.append(point(shore[i]))
    var arrays := []
    arrays.resize(Mesh.ARRAY_MAX)
    arrays[Mesh.ARRAY_VERTEX] = lines
    var mesh := ArrayMesh.new()
    mesh.add_surface_from_arrays(Mesh.PRIMITIVE_LINES,arrays)
    var color := StandardMaterial3D.new()
    color.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    color.albedo_color = Color("ce9856")
    mesh.surface_set_material(0,color)
    var error := ResourceSaver.save(mesh,"res://interior/world.res",ResourceSaver.FLAG_COMPRESS)
    quit(error)
