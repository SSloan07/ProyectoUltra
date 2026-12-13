extends SceneTree
## Compilación de mallas, mapas UV y expresiones para la versión web.

const OUT := "res://cast/"
var archive := ZIPReader.new()
var input: FileAccess
var files := {}
var colors := {}


func _initialize():
    var source := OS.get_cmdline_user_args()[0]
    DirAccess.make_dir_recursive_absolute(OUT)
    if archive.open(source.path_join("mh.zip")) != OK:
        fail("No se pudo abrir el archivo de materiales.")
        return
    input = FileAccess.open(source.path_join("actors.buffer"), FileAccess.READ)
    if not input:
        fail("Falta la geometría del reparto.")
        return
    texture("eyes", "eyes/materials/brown_eye.png", 512)
    texture("hazel", "eyes/materials/brownlight_eye.png", 512)
    texture("grey", "eyes/materials/grey_eye.png", 512)
    texture("brows", "eyebrows/eyebrow001/eyebrow001.png", 512)
    texture("brows_f", "eyebrows/eyebrow006/eyebrow006.png", 512)
    texture("suit", "clothes/male_elegantsuit01/", 1024)
    texture("blouse", "clothes/female_elegantsuit01/", 1024)
    texture("hat", "clothes/fedora01/", 512)
    texture("boots", "clothes/shoes04/", 256)
    texture("shoes", "clothes/shoes03/", 256)
    var count := 0
    while input.get_position() < input.get_length():
        build_actor(count)
        count += 1
    print("Reparto compilado · ", count, " modelos · ", files.size(), " mapas de materiales.")
    archive.close()
    quit(0)


func fail(detail):
    push_error(detail)
    quit(1)


func texture(key: String, location: String, size: int, skin := false):
    if files.has(key):
        return
    if location.ends_with("/"):
        for path in archive.get_files():
            if path.begins_with(location) and "diffuse" in path and path.ends_with(".png"):
                location = path
                break
    var img := Image.new()
    if img.load_png_from_buffer(archive.read_file(location)) != OK:
        fail("Falta el mapa de materiales " + location)
        return
    if skin:
        # Dos islas de la malla, cara y cuello, empaquetadas con las UV del generador.
        var w := img.get_width() / 256
        var h := img.get_height() / 256
        colors[key] = img.get_pixel(int(.87 * img.get_width()), int(.475 * img.get_height()))
        var atlas := Image.create(94*w,276*h,false,img.get_format())
        atlas.blit_rect(img,Rect2i(162*w,44*h,94*w,212*h),Vector2i.ZERO)
        atlas.blit_rect(img,Rect2i(50*w,4*h,94*w,64*h),Vector2i(0,212*h))
        img = atlas
    var aspect := float(img.get_width())/img.get_height()
    img.resize(roundi(size*aspect), size, Image.INTERPOLATE_LANCZOS)
    img.generate_mipmaps()
    var map := PortableCompressedTexture2D.new()
    map.set_keep_compressed_buffer(true)
    map.create_from_image(img, PortableCompressedTexture2D.COMPRESSION_MODE_LOSSY, false, .85)
    if ResourceSaver.save(map, OUT + key + ".res") != OK:
        fail("No se pudo guardar " + key)
    files[key] = location


func vectors(n: int) -> PackedVector3Array:
    var floats := input.get_buffer(n * 12).to_float32_array()
    var output := PackedVector3Array()
    output.resize(n)
    for i in n:
        output[i] = Vector3(floats[3*i], floats[3*i+1], floats[3*i+2])
    return output


func coords(n: int) -> PackedVector2Array:
    var floats := input.get_buffer(n * 8).to_float32_array()
    var output := PackedVector2Array()
    output.resize(n)
    for i in n:
        output[i] = Vector2(floats[2*i], floats[2*i+1])
    return output


func build_actor(number: int):
    var meta = JSON.parse_string(input.get_line())
    var body := ArrayMesh.new()
    var face := ArrayMesh.new()
    face.add_blend_shape("blink")
    face.add_blend_shape("speech")
    face.add_blend_shape("smile")
    # El formato octaédrico de Godot debe recibir normales unitarias completas.
    face.blend_shape_mode = Mesh.BLEND_SHAPE_MODE_NORMALIZED
    var joints := PackedVector3Array()
    for point in meta.joints:
        joints.append(Vector3(point[0], point[1], point[2]))
    texture(meta.skin, "skins/" + meta.skin + "/", 1024, true)
    body.set_meta("joints", joints)
    body.set_meta("skin", meta.skin)
    body.set_meta("tone", colors[meta.skin])
    for part in meta.parts:
        var tag: String = part[0]
        var n: int = part[1]
        var arrays := []
        arrays.resize(Mesh.ARRAY_MAX)
        arrays[Mesh.ARRAY_VERTEX] = vectors(n)
        arrays[Mesh.ARRAY_NORMAL] = vectors(n)
        arrays[Mesh.ARRAY_TEX_UV] = coords(n)
        arrays[Mesh.ARRAY_BONES] = input.get_buffer(n*16).to_int32_array()
        arrays[Mesh.ARRAY_WEIGHTS] = input.get_buffer(n*16).to_float32_array()
        arrays[Mesh.ARRAY_INDEX] = input.get_buffer(int(part[2])*4).to_int32_array()
        if tag == "face":
            var shapes := []
            for i in 3:
                var shape := []
                shape.resize(Mesh.ARRAY_MAX)
                shape[Mesh.ARRAY_VERTEX] = vectors(n)
                shape[Mesh.ARRAY_NORMAL] = vectors(n)
                shapes.append(shape)
            face.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays, shapes)
        else:
            if tag.begins_with("short") or tag.begins_with("bob") or tag.begins_with("afro"):
                texture(tag, "hair/" + tag + "/", 512)
            body.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
            body.surface_set_name(body.get_surface_count()-1, tag)
    for m in [body, face]:
        var name := ("body" if m == body else "face") + str(number)
        if ResourceSaver.save(m, OUT + name + ".res", ResourceSaver.FLAG_COMPRESS) != OK:
            fail("No se pudo guardar " + name)
