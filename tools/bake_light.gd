extends SceneTree
## Volumen de luz fija a 10 cm por celda. Solo para preparar los recursos.
## godot --headless --path godot --script ../tools/bake_light.gd

const Interior := preload("res://salon.gd")
const ROOMS := preload("res://visit.gd").ROOMS
const COUNTS := [5,4,6,6,4,6,3]
const NX := 104
const NY := 40
const NZ := 88
const CELLS := NX*NY*NZ
const SIZE := Vector3(Interior.WIDTH,Interior.HEIGHT,Interior.DEPTH)
const START := Vector3(-.5,0.,-.5)*SIZE
const STEP := SIZE/Vector3(NX,NY,NZ)
const CENTER := START+STEP*.5
const DEST := "res://interior/light/"


func _initialize():
    DirAccess.make_dir_recursive_absolute(DEST)
    for room in ROOMS.size():
        var floorplan := Interior.new()
        floorplan.layout(room,COUNTS[room])
        var texture := _volume(floorplan)
        var path: String = DEST+ROOMS[room]+".res"
        var saved := ResourceSaver.save(texture,path)
        print(ROOMS[room]," · ",floorplan.fixtures.size()," lámparas · ",texture.get_size())
        floorplan.free()
        if saved != OK:
            push_error("Error al guardar "+path)
            quit(1)
            return
    quit(0)


func _lower(p: Vector3) -> Vector3i:
    return Vector3i(((p-START)/STEP).floor().max(Vector3.ZERO))


func _upper(p: Vector3) -> Vector3i:
    return Vector3i(((p-START)/STEP).ceil().min(Vector3(NX,NY,NZ)))


func _solid(grid: PackedFloat32Array, matrix: Transform3D):
    # Solo piezas con volumen significativo. Las molduras y los tiradores
    # no deben introducir bandas de sombra sobre sus propios paneles.
    var size := matrix.basis.get_scale().abs()
    if size.x*size.y*size.z < .011 or size.min_axis_index()==1 and size.y<.035:
        return
    var reach := (matrix.basis.x.abs()+matrix.basis.y.abs()+matrix.basis.z.abs())*.5
    var lo := _lower(matrix.origin-reach)
    var hi := _upper(matrix.origin+reach)
    var inverse := matrix.affine_inverse()
    var margin := .5*Vector3.ONE+Vector3(.018,.024,.018)/size
    for y in range(lo.y,hi.y):
        for z in range(lo.z,hi.z):
            var index := (y*NZ+z)*NX
            for x in range(lo.x,hi.x):
                var p := (inverse*(CENTER+STEP*Vector3(x,y,z))).abs()
                if p.x<=margin.x and p.y<=margin.y and p.z<=margin.z:
                    grid[index+x] = 1.


func _lamp(grid: PackedFloat32Array, pos: Vector3, energy: float, radius: float):
    var lo := _lower(pos-Vector3.ONE*radius)
    var hi := _upper(pos+Vector3.ONE*radius)
    var desk := pos.y<1.35
    var limit := 1./(radius*radius)
    for y in range(lo.y,hi.y):
        var height := CENTER.y+y*STEP.y
        var falloff := energy
        if desk:
            # Pantalla opaca por encima de la bombilla y madera bajo la mesa.
            falloff *= smoothstep(.69,.79,height)*(1.-.91*smoothstep(.0,.205,height-pos.y))
        for z in range(lo.z,hi.z):
            var index := (y*NZ+z)*NX
            var yz := pow(height-pos.y,2)+pow(CENTER.z+z*STEP.z-pos.z,2)
            for x in range(lo.x,hi.x):
                var dx := CENTER.x+x*STEP.x-pos.x
                var d := yz+dx*dx
                var r := maxf(0.,1.-d*limit)
                grid[index+x] += falloff*r*r/(1.+5.2*d)


func _spread(grid: PackedFloat32Array, stride: int, extent: int, radius: int) -> PackedFloat32Array:
    # Filtro de caja separable con suma móvil. No hay rayos por fotograma.
    var result := PackedFloat32Array()
    result.resize(CELLS)
    var factor := 1./(2.*radius+1.)
    for block in range(0,CELLS,extent*stride):
        for row in stride:
            var cursor := block+row
            var total := 0.
            for i in radius:
                total += grid[cursor+i*stride]
            for i in extent:
                if i+radius<extent: total += grid[cursor+radius*stride]
                if i>radius: total -= grid[cursor-(radius+1)*stride]
                result[cursor] = total*factor
                cursor += stride
    return result


func _soften(grid: PackedFloat32Array, radius: int) -> PackedFloat32Array:
    var x := _spread(grid,1,NX,radius)
    var z := _spread(x,NX,NZ,radius)
    return _spread(z,NX*NZ,NY,radius)


func _volume(layout: Interior) -> PortableCompressedTexture2D:
    var solid := PackedFloat32Array()
    solid.resize(CELLS)
    for kind in ["wood","box","leather","wall"]:
        for part in layout.batches.get(kind,[]):
            _solid(solid,part[0])
    var near := _soften(solid,2)
    var far := _soften(near,4)
    var warm := PackedFloat32Array()
    warm.resize(CELLS)
    for light in layout.fixtures:
        _lamp(warm,light[0],light[1],light[2])
    # Ocho cortes por fila, sin interpolar entre los bordes del atlas.
    var data := PackedByteArray()
    data.resize(CELLS*3)
    for y in NY:
        for z in NZ:
            var offset := ((y/8*NZ+z)*NX*8+y%8*NX)*3
            var row := (y*NZ+z)*NX
            for x in NX:
                var index := row+x
                data[offset+x*3] = clampi(roundi(195.*sqrt(warm[index])),0,255)
                data[offset+x*3+1] = clampi(roundi(255.*(.87*near[index]+.57*far[index])),0,255)
    var atlas := Image.create_from_data(NX*8,NZ*5,false,Image.FORMAT_RGB8,data)
    var texture := PortableCompressedTexture2D.new()
    texture.set_keep_compressed_buffer(true)
    texture.create_from_image(atlas,PortableCompressedTexture2D.COMPRESSION_MODE_LOSSLESS)
    return texture
