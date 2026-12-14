extends RefCounted
## Gorra de ocho paños. Las cotas parten del punto medio entre los ojos.
## Copa, banda y visera comparten una sola malla y un único material.

const CLOTH := ["655949","484541","716450","4c5151","574737"]
const STEPS := 64
const PROFILE := [
    # radio lateral, altura, profundidad, desplazamiento, caída frontal
    [.079,.014,.107,-.076,.025],
    [.081,.030,.109,-.076,.018],
    [.090,.024,.133,-.067,.006],
    [.095,.045,.151,-.065,-.013],
    [.096,.067,.145,-.073,-.029],
    [.094,.088,.139,-.078,-.034],
    [.088,.106,.123,-.084,-.029],
    [.075,.118,.100,-.090,-.019],
    [.052,.125,.071,-.096,-.012],
    [.028,.128,.036,-.101,-.007],
    [.001,.129,.001,-.102,0.]
]


static func _connect(tool: SurfaceTool,index: int, stride: int):
    for j in [index-stride-1,index-stride,index,index,index-1,index-stride-1]:
        tool.add_index(j)


static func cap(id: int, hair_height: float) -> MeshInstance3D:
    var tool := SurfaceTool.new()
    tool.begin(Mesh.PRIMITIVE_TRIANGLES)
    var wool := ShaderMaterial.new()
    wool.shader = preload("res://interior/cap.gdshader")
    wool.set_shader_parameter("surfaces",preload("res://interior/materials.png"))
    wool.set_shader_parameter("dye",Color(CLOTH[id%CLOTH.size()]))
    tool.set_material(wool)
    for row in PROFILE.size():
        var r: Array = PROFILE[row]
        for i in STEPS+1:
            var a := TAU*i/STEPS
            var seam := 1.-.024*pow(maxf(0.,cos(a*8.)),3)
            var x: float = sin(a)*r[0]*seam
            var y: float = r[1]+cos(a)*r[4]+.0017*sin(13.*a+id)*sin(row*.31)
            y += maxf(0.,hair_height-.113)*smoothstep(3.,7.,row)
            var z: float = r[3]+r[2]*cos(a)*seam
            tool.set_uv(Vector2(8.*i/STEPS,row/10.))
            tool.set_color(Color.WHITE*(.55 if row<2 else 1.))
            tool.add_vertex(Vector3(x,y,z))
            if row and i:
                _connect(tool,row*(STEPS+1)+i,STEPS+1)
    var offset := PROFILE.size()*(STEPS+1)
    for j in 3:
        for i in 25:
            var t := j*.5
            var u := (i-12)/12.
            var a := u*1.26
            var x := (.080+.008*t)*sin(a)
            var z := -.071+.104*cos(a)+.068*t*(1.-u*u)
            var y := .038-.012*u*u-.016*t
            tool.set_uv(Vector2(-3.+u,.28*t))
            tool.set_color(Color(.70,.70,.70))
            tool.add_vertex(Vector3(x,y,z))
            if i and j:
                _connect(tool,offset+j*25+i,25)
    tool.generate_normals()
    var piece := MeshInstance3D.new()
    piece.mesh = tool.commit()
    piece.rotation.z = -.038 if id%3 else .052
    return piece
