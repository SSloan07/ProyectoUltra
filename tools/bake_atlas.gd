extends SceneTree
## Proyecta las líneas de costa de world.res a una máscara compacta de tierra.
## godot --headless --path godot --script ../tools/bake_atlas.gd

const WIDTH := 1536
const HEIGHT := WIDTH/2


func _project(p: Vector3) -> Vector2:
    return Vector2(.5+atan2(p.x,p.z)/TAU,.5-asin(clampf(p.y,-1.,1.))/PI)*Vector2(WIDTH,HEIGHT)


func _initialize():
    var coast: ArrayMesh = preload("res://interior/world.res")
    var vertices: PackedVector3Array = coast.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
    var crossings := []
    for x in WIDTH: crossings.append([])
    for i in range(0,vertices.size(),2):
        var a := _project(vertices[i])
        var b := _project(vertices[i+1])
        if absf(a.x-b.x)>WIDTH*.5:
            if a.x<b.x: a.x+=WIDTH
            else: b.x+=WIDTH
        for x in range(roundi(minf(a.x,b.x)),roundi(maxf(a.x,b.x))):
            var hit := lerpf(a.y,b.y,(x+.5-a.x)/(b.x-a.x))
            crossings[x%WIDTH].append(roundi(hit))
    # Desde el polo norte se alternan tierra y océano en cada cruce.
    var map := Image.create(WIDTH,HEIGHT,false,Image.FORMAT_L8)
    for x in WIDTH:
        crossings[x].sort()
        var start := -1
        for y in crossings[x]:
            if start<0:
                start = y
            else:
                for j in range(start,y):
                    map.set_pixel(x,j,Color.WHITE)
                start = -1
    map.generate_mipmaps()
    var mask := PortableCompressedTexture2D.new()
    mask.set_keep_compressed_buffer(true)
    mask.create_from_image(map,PortableCompressedTexture2D.COMPRESSION_MODE_LOSSLESS)
    quit(ResourceSaver.save(mask,"res://interior/atlas.res"))
