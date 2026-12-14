extends "res://departments.gd"
## Se instancia únicamente el despacho que se está visitando.

const WIDTH := 10.4
const DEPTH := 8.8
const HEIGHT := 3.85
const NAMES := ["PLANIFICACIÓN","ANÁLISIS","DISEÑO","IMPLEMENTACIÓN",
    "PRUEBAS E INTEGRACIÓN","MANTENIMIENTO","DIRECCIÓN"]
const COLORS := ["205144","773f34","294b5c","40523c","3f474e","693e29","184437"]
const ARCHIVE := ["ORDEN DEL DÍA","CASOS EN ESTUDIO","PLANOS","TALLER",
    "VERIFICACIÓN","REGISTRO","CONSEJO"]
const EXIT := Vector3(0,1.48,DEPTH*.5-.39)
const CLOCK := Vector3(0,2.946,-DEPTH*.5+.21)
const BOARD := Vector3(WIDTH*.5-.25,2.103,0)
const SUN := Vector3(-16.4,-106.,0)
var actors := {}
var positions := []
var ceiling_fan := Node3D.new()
var clock_hands: Array[MeshInstance3D] = []
var label: Label3D
var room: int
var active_indicator: MeshInstance3D
var local_time := 0.0
var air_time := 0.0


func build(index: int, crew: Array):
    layout(index,crew.size())
    _team(crew)
    _air()
    bake()


func layout(index: int, count: int):
    room = index
    rng.seed = 1925 + index
    _shell()
    _lights()
    _furnish()
    _places(count)


static func slope() -> Vector2:
    var ray := -Basis.from_euler(SUN*PI/180.).z
    return -Vector2(ray.y,ray.z)/ray.x


func _air():
    # Partículas visibles solo en los tres haces que entran por las ventanas.
    for center in [-2.76,0.0,2.76]:
        for i in 53:
            var x := rng.randf_range(-4.77,.71)
            var y := rng.randf_range(1.22,3.1)-slope().x*(x+5.2)
            var z := rng.randf_range(-.91,.91)+float(center)-slope().y*(x+5.2)
            var size := rng.randf_range(.006,.018)
            if y>.16 and z<3.67:
                piece("dust",Vector3(x,y,z),Vector3(size,size,1),"ffe5aaa1")


func _shell():
    piece("floor",Vector3.ZERO,Vector3(WIDTH,1,DEPTH),"ba855f")
    piece("rug",Vector3(0,.006,.0),Vector3(3.29,1,6.47),"f7deb9")
    panel(0,HEIGHT+.06,0,WIDTH,.12,DEPTH,"b5ab95","ceiling")
    for x in [-3.68,-1.78,1.78,3.68]:
        panel(x,HEIGHT-.059,0,.156,.14,DEPTH,NUT)
        box(x,HEIGHT-.136,0,.048,.017,DEPTH,GOLD)
    for z in [-2.54,0,2.54]:
        panel(0,HEIGHT-.048,z,WIDTH,.106,.159,NUT)
    for i in 4:
        var length := WIDTH if i%2==0 else DEPTH
        var depth := DEPTH if i%2==0 else WIDTH
        frame = Transform3D(Basis(Vector3.UP,i*PI*.5),Vector3.ZERO)*at(0,0,-depth*.5)
        _wall(length,i==1)
        if i == 0:
            _nameplate()
            _clock()
        if i == 1:
            for window in [-2.76,0,2.76]:
                _window(window)
                radiator(window)
        if i == 2:
            _door()
        if i == 3:
            _notice_board()
    frame = Transform3D.IDENTITY
    _skyline()


func _wall(length: float, windowed: bool):
    panel(0,.531,0,length,1.064,.10,"391f18")
    var n := roundi(length/.76)
    var cell := length/n
    for i in n:
        var x := -.5*length + cell*(i+.5)
        panel(x,.557,.054,cell-.054,.853,.035,OAK)
        panel(x,.557,.075,cell-.166,.746,.029,NUT)
        panel(x,.557,.089,cell-.224,.669,.018,"6a3826")
    panel(0,.081,.063,length,.148,.132,NUT)
    panel(0,1.062,.066,length,.084,.144,OAK)
    panel(0,1.117,.077,length,.029,.162,NUT)
    panel(0,1.097,.143,length,.009,.009,GOLD,"metal")
    if windowed:
        for x in [-4.27,-1.38,1.38,4.27]:
            panel(x,2.26,0,.53,2.5,.13,NUT)
        panel(0,3.635,0,length,.49,.16,NUT)
    else:
        panel(0,2.405,0,length,2.743,.08,COLORS[room],"wall")
        for x in [-length*.456,-length*.289,length*.289,length*.456]:
            panel(x,2.025,.071,.146,3.31,.135,"603420")
            for dx in [-.051,.051]:
                panel(x+dx,2.249,.141,.009,2.68,.009,GOLD,"metal")
            for y in [1.07,3.524,3.617]:
                panel(x,y,.09,.211,.065,.169,OAK)
    for i in 4:
        panel(0,3.599+i*.067,.04,length,.075,.131+i*.094,OAK if i%2 else NUT)
    box(0,3.564,.104,length,.016,.012,GOLD)


func _window(x):
    var original := frame
    frame *= at(x,0,0)
    for s in [-1,1]:
        panel(1.174*s,2.24,.06,.126,2.47,.187,"553123")
        for dx in [-.033,.033]:
            box(1.174*s+dx,2.24,.156,.012,2.44,.012,GOLD)
        panel(.561*s,2.234,.014,.033,2.33,.057,"38271e")
    panel(0,2.23,.018,.083,2.321,.091,NUT)
    for i in 4:
        panel(0,1.37+.58*i,.04,2.275,.039,.057,"3d251b")
    panel(0,1.115,.12,2.52,.081,.298,OAK)
    for j in 5:
        panel(0,3.35-j*.067,.088,2.37,.036,.105,NUT)
    for s in [-1,1]:
        _curtain(s)
    rod(Vector3(-1.35,3.416,.246),Vector3(1.35,3.416,.246),.026,GOLD,"brass")
    panel(0,3.366,.238,2.737,.184,.134,"593124")
    frame = original


func _curtain(side: int):
    var cloth := SurfaceTool.new()
    cloth.begin(Mesh.PRIMITIVE_TRIANGLES)
    cloth.set_material(_material("plush"))
    # Cada pliegue se estrecha en la abrazadera y cae libre hasta el dobladillo.
    const SEGMENTS := 40
    const ROWS := 20
    for j in ROWS+1:
        var v := j/float(ROWS)
        var width := .232+pow(absf(v-.54)*1.91,.62)*.374
        for i in SEGMENTS+1:
            var u := i/float(SEGMENTS)
            var wave := sin(u*TAU*5+.66*v)
            var x := side*(1.368-width*(1.-u))
            var y := 3.381-3.045*v+.026*v*wave
            var z := .233+width*.084*wave+.064*(1.-u)
            cloth.set_color(Color("6b342c")*(.80+.19*wave))
            cloth.add_vertex(Vector3(x,y,z))
            if i==0 or j==0: continue
            var n := j*(SEGMENTS+1)+i
            var corner := n-SEGMENTS-2
            var across := corner+1 if side>0 else n-1
            var down := n-1 if side>0 else corner+1
            for k in [corner,across,n,n,down,corner]:
                cloth.add_index(k)
    cloth.generate_normals()
    var node := MeshInstance3D.new()
    node.mesh = cloth.commit()
    node.transform = frame
    add_child(node)
    rod(Vector3(side*1.053,1.702,.336),Vector3(side*1.381,1.784,.296),.02,GOLD,"brass")
    rod(Vector3(side*1.079,1.693,.331),Vector3(side*1.117,1.516,.346),.008,GOLD,"brass")
    ball(side*1.117,1.496,.346,.042,.113,.039,GOLD,"knob")


func _skyline():
    # Un cristal por vano en una sola llamada, detrás de la carpintería.
    for z in [-2.76,0.,2.76]:
        piece("sky",Vector3(-5.226,2.24,z),Vector3(2.38,2.44,1.),Color.WHITE,
              Basis(Vector3.UP,PI*.5))


func _nameplate():
    panel(0,2.02,.103,3.50,.674,.139,EDGE)
    panel(0,2.02,.18,3.399,.579,.025,GOLD,"metal")
    panel(0,2.02,.195,3.356,.534,.017,"18362e","leather")
    for s in [-1,1]:
        box(0,2.02+s*.234,.209,3.304,.007,.008,"dba657")
        piece("metal",Vector3(s*1.498,2.02,.209),Vector3(.078,.078,.018),GOLD,Basis(Vector3.BACK,PI*.25))
    var size := .201 if room!=4 else .17
    label = inscription(NAMES[room],0,2.02,.219,size,"d5bc83")
    label.shaded = false
    for s in [-1,1]:
        _sconce(1.986*s,2.098)


func _sconce(x,y):
    brass(x,y,.108,.081,.31,"83552b")
    rod(Vector3(x,y-.11,.088),Vector3(x,y-.11,.317),.019,GOLD,"brass")
    brass(x,y-.088,.316,.103,.09)
    piece("globe",Vector3(x,y+.066,.316),Vector3(.244,.357,.244),"ffffff",
          Basis(Vector3.RIGHT,PI))
    halo(x,y+.06,.316,1.17,"ffc5706c")
    brass(x,y+.235,.316,.041,.026)
    piece("ring",Vector3(x,y+.092,.316),Vector3(.128,.095,.128),GOLD)
    bulb(x,y+.056,.422,1.34,2.18)


func _clock():
    var center := Vector3(0,2.946,.188)
    rod(center-Vector3.BACK*.153,center,.435,EDGE,"turned")
    piece("ring",center,Vector3.ONE*.424,GOLD,Basis(Vector3.RIGHT,PI/2))
    rod(center,center+Vector3.BACK*.019,.387,"f3dfb7","turned")
    for i in 60:
        var a := TAU*i/60.
        piece("metal",center+Vector3(sin(a)*.361,cos(a)*.361,.024),
              Vector3(.008,.037 if i%5==0 else .016,.003),BLACK,Basis(Vector3.BACK,-a))
    inscription("U L T R A",0,center.y+.164,.216,.04,"604124")
    ball(0,center.y,.258,.041,.041,.028,GOLD,"knob")
    var roman := ["XII","I","II","III","IV","V","VI","VII","VIII","IX","X","XI"]
    for i in 12:
        var a := i*TAU/12.0
        inscription(roman[i],sin(a)*.302,center.y+cos(a)*.302,.22,.079,BLACK)
    for i in 2:
        var hand := MeshInstance3D.new()
        var bar := BoxMesh.new()
        bar.size = Vector3(.015 if i else .025,.28 if i else .206,.013)
        var material := StandardMaterial3D.new()
        material.albedo_color = Color(BLACK)
        bar.material = material
        hand.mesh = bar
        add_child(hand)
        clock_hands.append(hand)
    _time()


func _time():
    var now := Time.get_datetime_dict_from_unix_time(int(Time.get_unix_time_from_system())-18000)
    var hours := now.hour as float
    var minutes := now.minute as float
    var turns := [(hours+minutes/60.0)/12.0, minutes/60.0]
    for i in 2:
        var hand := clock_hands[i]
        hand.rotation.z = -TAU*turns[i]
        hand.position = Vector3(0,2.946,-DEPTH*.5+.236+.008*i)+hand.basis.y*(.104 if i else .073)


func _door():
    panel(0,1.459,.162,1.919,2.918,.209,NUT)
    panel(0,1.369,.293,1.626,2.728,.115,"70412a")
    for s in [-1,1]:
        panel(.833*s,1.409,.313,.125,2.825,.169,EDGE)
        panel(.834*s,1.407,.407,.066,2.805,.034,OAK)
        panel(.355*s,.536,.357,.572,.813,.043,NUT)
        panel(.355*s,.536,.388,.48,.689,.023,OAK)
    box(0,1.827,.352,1.336,1.41,.061,"a3a386")
    box(0,1.812,.39,1.14,.292,.027,"233a32")
    inscription("DIRECTORIO",0,1.81,.411,.135,"fae1af")
    brass(-.629,1.03,.409,.056,.192)
    ball(-.629,1.043,.48,.123,.113,.118,GOLD,"knob")
    panel(0,2.836,.303,2,.137,.234,OAK)
    panel(0,2.942,.318,2.126,.059,.289,NUT)
    for s in [-1,1]:
        _sconce(s*1.482,2.088)


func _notice_board():
    panel(0,2.103,.147,3.663,1.94,.153,NUT)
    box(0,2.103,.231,3.486,1.794,.032,"274039")
    inscription(ARCHIVE[room],0,2.741,.27,.138)
    # Papeles superpuestos, planos y recortes. Solo atrezo, sin datos del proyecto.
    for i in 10:
        var top := i < 5
        var x := (i%5-2)*.617+rng.randf_range(-.045,.045)
        var y := (2.26 if top else 1.66)+rng.randf_range(-.054,.054)
        var size := rng.randf_range(.354,.526)
        var roll := rng.randf_range(-.13,.13)
        var axis := Basis(Vector3.BACK,roll)
        var position := Vector3(x,y,.258+.002*i)
        document(([2,0,1,3,4,5,4,0,2,1][i]+room)%6,position,size,axis)
        var pin := position+axis*Vector3(0,.54*size,.009)
        ball(pin.x,pin.y,pin.z,.024,.024,.018,"8d3627" if i%2 else GOLD,"knob")
    for x in [-1.07,1.07]:
        rod(Vector3(x,3.018,.212),Vector3(x,3.08,.553),.019,GOLD,"brass")
        rod(Vector3(x-.326,3.063,.553),Vector3(x+.326,3.063,.553),.064,GOLD,"brass")
        bulb(x,2.887,.54,.69,1.62)


func _lights():
    var sun := DirectionalLight3D.new()
    sun.rotation_degrees = SUN
    sun.light_color = Color("ffe9cb")
    sun.light_energy = 1.93
    sun.shadow_enabled = true
    sun.shadow_opacity = .95
    sun.shadow_bias = .031
    sun.shadow_normal_bias = .66
    sun.directional_shadow_max_distance = 15
    sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
    add_child(sun)
    # Relleno frontal suave para que se lean los gestos a contraluz.
    var fill := DirectionalLight3D.new()
    fill.rotation_degrees = Vector3(-31,-53,0)
    fill.light_color = Color("c2e5ff")
    fill.light_energy = .29
    add_child(fill)
    for x in [-2.97,2.97]:
        for z in [-2.36,2.36]:
            brass(x,3.452,z,.018,.774)
            brass(x,3.732,z,.144,.097)
            brass(x,3.203,z,.102,.105,"966133")
            brass(x,3.148,z,.129,.018)
            ball(x,2.965,z,.465,.415,.465,"ffffff","globe")
            halo(x,2.925,z,1.84,"ffc67a63")
            bulb(x,2.965,z,.89,2.64)
            piece("ring",Vector3(x,2.928,z),Vector3(.242,.137,.242),GOLD)
            piece("ring",Vector3(x,2.842,z),Vector3(.206,.107,.206),GOLD)
            brass(x,2.756,z,.038,.066)
    brass(0,3.588,0,.031,.501)
    brass(0,3.359,0,.127,.153)
    ball(0,3.189,0,.256,.272,.256,"ffffff","globe")
    halo(0,3.189,0,1.53,"ffce805c")
    bulb(0,3.17,0,.92,2.84)
    add_child(ceiling_fan)
    ceiling_fan.position.y = 3.358
    for i in 4:
        var blade := MeshInstance3D.new()
        var shape := BoxMesh.new()
        shape.size = Vector3(1.216,.031,.19)
        var varnish := StandardMaterial3D.new()
        varnish.albedo_color = Color(NUT)
        shape.material = varnish
        blade.mesh = shape
        blade.rotation.y = PI*.5*i
        blade.position = blade.basis.x*.674
        ceiling_fan.add_child(blade)


func _furnish():
    for s in [-1,1]:
        library(3.354*s,-4.128,0.0,1.866)
        library(4.947,2.988*s,-PI*.5,1.92)
        filing_cabinet(4.824,s*.7,-PI*.5)
        fern(4.17*s,3.616)
    fern(-4.423,-3.268)
    fern(4.311,-3.402)
    filing_cabinet(-2.469,3.99,PI)
    filing_cabinet(2.469,3.99,PI)
    showcase(room)


func _meeting_table():
    collision(0,.396,3.122,1.037)
    shade(0,.014,.396,4.208,2.48)
    for side in [-1,1]:
        panel(.918*side,.351,.396,.21,.702,.692,NUT)
    panel(0,.746,.396,3.122,.12,1.037,OAK)
    box(0,.807,.396,2.812,.009,.811,"183731")
    for i in range(-1,2):
        stationery(.746*i,.812,.671)


func _places(count: int):
    var side := -1 if room in [1,3,5] else 1
    var first := Vector3(-.89*side,0,.618) if room!=6 else Vector3(-.978,0,1.49)
    var stagger := .31*sin(room*2.91)
    positions = [
        [first,.27*side,false], [Vector3(0,0,-3.244),0.0,true],
        [Vector3(-3.636,0,-1.71+stagger),PI*.5-.19,true],
        [Vector3(3.686,0,-1.71-stagger),-PI*.5+.22,true],
        [Vector3(3.686,0,1.43),-PI*.5-.27,true],
        [Vector3(-3.636,0,1.43),PI*.5+.27,true]
    ]
    if room==6:
        _meeting_table()
        positions[2] = [Vector3(1.663,0,-1.194),-.642,false]
    for i in range(1,mini(count,positions.size())):
        if positions[i][2]:
            var pos: Vector3 = positions[i][0]
            desk(pos.x,pos.z,positions[i][1],room+i-1)


func _team(crew):
    for i in mini(crew.size(),positions.size()):
        var person = preload("res://actor.gd").new()
        var spec = crew[i]
        add_child(person)
        person.position = positions[i][0]
        person.rotation.y = positions[i][1]
        person.build(spec.role,int(spec.model),positions[i][2])
        actors[spec.role] = person
        if not person.seated:
            collision(person.position.x,person.position.z,.444,.349)
            shade(person.position.x,.014,person.position.z,.955,.621)
    active_indicator = MeshInstance3D.new()
    var lamp := SphereMesh.new()
    lamp.radius = .041
    lamp.height = .082
    var m := StandardMaterial3D.new()
    m.albedo_color = Color("96ffc4")
    m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    lamp.material = m
    active_indicator.mesh = lamp
    active_indicator.visible = false
    add_child(active_indicator)


func tick(dt: float, point: Vector3, reduced: bool):
    if not reduced:
        ceiling_fan.rotation.y = fmod(ceiling_fan.rotation.y+dt*.62,TAU)
        air_time += dt
        airborne.set_shader_parameter("seconds",air_time)
    local_time += dt
    if local_time > 15:
        _time()
        local_time = 0
    for person in actors.values():
        person.reduced = reduced
        person.tick(dt,point)


func mark(role: String):
    active_indicator.visible = actors.has(role)
    for who in actors:
        actors[who].active = role == who
    if active_indicator.visible:
        var actor = actors[role]
        active_indicator.position = actor.position+Vector3.UP*(actor.eyes.y+.247)
