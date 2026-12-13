extends Node3D
## Maqueta en metros. Se agrupan los muebles por geometría para WebGL.

const OAK = "75472d"
const WALNUT = "48271d"
const EBONY = "291b1a"
const BRASS = "dfa965"
const VELLUM = "f4dca2"
const BOOKS = ["934732","91513a","365355","bea269","455e51","695245","c19363"]
const SKINS = ["d99769","a76648","e9ad7a","8d5137"]
const SUITS = ["334043","6c3740","51483a","3e505c","8e5b38","e4cd9d"]
const WALLS = ["22534a","633d37","345367","31564b","39565d","604432"]
const RUGS = ["84382c","29505c","954e39","364755","794332","22514c"]
var poses := {}
var frame := Transform3D.IDENTITY
var rng := RandomNumberGenerator.new()


func piece(kind: String, center: Vector3, size: Vector3, color: String, basis = Basis.IDENTITY):
    if not poses.has(kind):
        poses[kind] = []
    poses[kind].append([frame * Transform3D(basis * Basis.from_scale(size), center), Color(color)])


func block(x, y, z, w, h, d, color, yaw = 0.0):
    piece("box", Vector3(x,y,z), Vector3(w,h,d), color, Basis(Vector3.UP,yaw))


func disc(x,y,z,r,h,color):
    piece("disc", Vector3(x,y,z), Vector3(r,h,r), color)


func oval(x,y,z,w,h,d,color):
    piece("sphere", Vector3(x,y,z), Vector3(w,h,d), color)


func rod(start: Vector3, end: Vector3, radius, color):
    var delta = end - start
    var basis = Basis(Quaternion(Vector3.UP, delta.normalized()))
    piece("disc",(start+end)*.5, Vector3(radius,delta.length(),radius),color,basis)


func bake():
    for kind in poses:
        var mesh
        match kind:
            "box", "light":
                mesh = BoxMesh.new()
            "disc":
                mesh = CylinderMesh.new()
                mesh.top_radius = 1
                mesh.bottom_radius = 1
                mesh.height = 1
                mesh.radial_segments = 16
                mesh.rings = 0
            "sphere":
                mesh = SphereMesh.new()
                mesh.radial_segments = 12
                mesh.rings = 7
        var material = StandardMaterial3D.new()
        material.vertex_color_use_as_albedo = true
        material.vertex_color_is_srgb = true
        material.roughness = .9
        material.shading_mode = BaseMaterial3D.SHADING_MODE_PER_VERTEX
        if kind == "light":
            material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        mesh.material = material
        var batch = MultiMesh.new()
        batch.transform_format = MultiMesh.TRANSFORM_3D
        batch.use_colors = true
        batch.mesh = mesh
        batch.instance_count = poses[kind].size()
        for i in batch.instance_count:
            var pose = poses[kind][i]
            batch.set_instance_transform(i, pose[0])
            batch.set_instance_color(i, pose[1])
        var model = MultiMeshInstance3D.new()
        model.multimesh = batch
        add_child(model)
    poses.clear()


func build(centers):
    rng.seed = 1926
    block(0,-.66,0,21.7,.55,12.8,EBONY)
    block(0,-.39,0,21.57,.018,12.67,BRASS)
    block(0,-.34,0,21.49,.09,12.59,"1d3735")
    for i in centers.size():
        frame = Transform3D(Basis.IDENTITY, centers[i])
        room(i)
    bake()


func room(i):
    block(0,-.18,0,6.48,.26,5.35,WALNUT)
    block(0,-.068,0,6.51,.024,5.38,BRASS)
    for a in 26:
        for b in 4:
            block(-3.125+a*.25,-.043,-1.95+b*1.3,.248,.05,1.293,
                ["936246","a16a47","a67852","9b6444"][rng.randi_range(0,3)])
    block(0,.012,0,5.12,.016,3.97,RUGS[i])
    for s in [-1,1]:
        block(2.46*s,.023,0,.034,.012,3.79,BRASS)
        block(0,.023,1.89*s,4.94,.012,.034,BRASS)
        for t in [-1,1]:
            block(2.24*s,.024,1.67*t,.22,.014,.22,BRASS, PI*.25)
            block(2.24*s,.032,1.67*t,.14,.012,.14,RUGS[i], PI*.25)
    block(0,1.35,-2.57,6.45,2.7,.14,WALLS[i])
    block(0,.39,-2.46,6.42,.78,.1,WALNUT)
    for y in [.13,.76,2.56,2.71]:
        block(0,y,-2.5,6.5,.095,.32,OAK)
        block(0,y+.055,-2.33,6.42,.024,.028,BRASS)
    for x in [-3.14,-1.54,1.54,3.14]:
        block(x,1.35,-2.39,.17,2.7,.21,WALNUT)
        block(x,1.35,-2.28,.035,2.61,.025,BRASS)
        block(x,2.52,-2.39,.28,.17,.28,OAK)
    for s in [-1,1]:
        block(3.17*s,.4,0,.13,.8,5.22,WALNUT)
        block(3.17*s,.818,0,.17,.04,5.22,BRASS)
        for z in [-2,-1,0,1,2]:
            block(3.17*s,.45,z,.22,.89,.13,OAK)
        if i in [0,5] or s == -1:
            cabinet(2.32*s, i == 5)
        else:
            plant(2.52*s,-1.89)
    if i in [1,2]:
        block(0,1.64,-2.35,2.86,1.52,.13,BRASS)
        block(0,1.64,-2.27,2.72,1.36,.05,"d6be8c" if i == 1 else "294656")
        for n in 8:
            var h = rng.randf_range(.25,1.04)
            var x = -1.065+n*.3
            if i == 1:
                block(x,1.08+h*.5,-2.23,.19,h,.03,WALLS[i])
            else:
                for dx in [-.11,.11]:
                    block(x+dx,1.08+h*.5,-2.23,.016,h,.02,VELLUM)
                block(x,1.08+h,-2.23,.23,.016,.02,VELLUM)
    else:
        piece("light",Vector3(0,1.65,-2.39),Vector3(2.82,1.61,.075),"8ba9b1")
        for x in [-1.4,-.7,0,.7,1.4]:
            block(x,1.65,-2.31,.055,1.66,.07,EBONY)
        for y in [1.45,2.06]:
            block(0,y,-2.31,2.84,.049,.07,EBONY)
        block(0,.85,-2.34,2.99,.11,.29,OAK)
    match i:
        0:
            disc(0,.38,0,.43,.76,WALNUT)
            for details in [[.78,1.27,.12,OAK],[.846,1.23,.016,BRASS],[.86,1.17,.015,"21463e"]]:
                disc(0,details[0],0,details[1],details[2],details[3])
            for k in 4:
                var angle = PI*.5*k + PI*.25
                person(-sin(angle)*1.52,-cos(angle)*1.52,angle,k,true)
            papers(-.56,.875,.43)
            papers(.56,.875,-.43)
            lamp(0,.87,0)
        1:
            desk(0,.9,2.94,1.1)
            lamp(-.95,.81,.8)
            papers(.44,.81,.95)
            person(-.89,-.93,.82,0,false)
            person(.89,-.93,-.82,1,false)
            plant(-2.51,1.87)
        2:
            for s in [-1,1]:
                drafting(s*1.37,.18)
                person(s*1.37,-.68,.16,s+2,false)
        3:
            for x in [-1.33,1.33]:
                for z in [-.96,1.04]:
                    desk(x,z,1.96,.89)
                    lamp(x+.61,.81,z)
                    typewriter(x-.16,z)
                    person(x-.16,z-.73,0,rng.randi_range(0,5),true)
        4:
            desk(0,.61,4.24,1.21)
            for n in 6:
                var x = -1.47+n*.57
                var h = rng.randf_range(.19,.68)
                disc(x,.84,.61,.17,.07,BRASS)
                disc(x,.84+h*.5,.61,.034,h,BRASS)
                oval(x,.84+h,.61,.26,.26,.26,"84ab9b" if n%2 else "d48145")
                disc(x,.99+h,.61,.056,.16,BRASS)
            person(-.97,-.35,.2,5,false)
            person(1.04,-.35,-.23,5,false)
            lamp(1.83,.81,.57)
        5:
            desk(.32,.44,2.92,1.1)
            for n in 5:
                papers(1,.81+n*.055,.41)
            lamp(-.57,.81,.52)
            person(.12,-.45,.14,4,false)
            person(-2.02,-1.25,PI,1,false)
            for x in [1.81,2.35]:
                rod(Vector3(x,0,-1.22),Vector3(x,2.32,-2.04),.042,OAK)
            for n in 8:
                block(2.08,.18+n*.275,-1.28-n*.097,.6,.045,.08,OAK)


func cabinet(x, files):
    block(x,1.15,-2.22,1.31,2.3,.46,WALNUT)
    for row in 5:
        var y = .12+row*.426
        block(x,y,-2.2,1.4,.058,.56,OAK)
        if files:
            for col in [-1,0,1]:
                block(x+col*.42,y+.21,-1.94,.39,.36,.11,OAK)
                block(x+col*.42,y+.21,-1.87,.13,.065,.03,BRASS)
        else:
            for n in 10:
                var h = rng.randf_range(.24,.37)
                var bx = x-.54+n*.12
                block(bx,y+.03+h/2,-1.97,.115,h,.22,BOOKS[rng.randi_range(0,BOOKS.size()-1)])
                block(bx,y+.08,-1.855,.099,.018,.014,BRASS)
    block(x,2.31,-2.2,1.42,.09,.57,OAK)


func desk(x,z,w,d):
    block(x,.75,z,w,.105,d,OAK)
    block(x,.69,z,w-.04,.025,d-.04,BRASS)
    for i in [-1,1]:
        for j in [-1,1]:
            var u = x+i*(w*.5-.12)
            var v = z+j*(d*.5-.12)
            block(u,.366,v,.1,.67,.1,WALNUT)
            block(u,.085,v,.114,.12,.114,BRASS)
    block(x,.597,z+d*.5-.13,w-.22,.16,.06,WALNUT)


func drafting(x,z):
    for s in [-1,1]:
        for t in [-1,1]:
            rod(Vector3(x+.71*s,.03,z+.47*t),Vector3(x+.71*s,1,z),.05,OAK)
    var old = frame
    frame = frame * Transform3D(Basis(Vector3.RIGHT,-.58),Vector3(x,1.067,z))
    block(0,0,0,1.93,.085,1.16,OAK)
    block(0,.049,0,1.71,.01,.99,VELLUM)
    for n in 6:
        block(-.64+n*.226,.057,0,.012,.009,.7,"60726d")
    for t in [-1,1]:
        block(0,.057,.35*t,1.28,.011,.013,"60726d")
    block(.59,.075,.16,.6,.015,.06,BRASS,-.8)
    frame = old


func lamp(x,y,z):
    disc(x,y+.038,z,.15,.059,BRASS)
    disc(x,y+.237,z,.026,.408,BRASS)
    block(x,y+.436,z,.41,.092,.22,"1a6b49")
    oval(x,y+.477,z,.42,.15,.24,"1a6b49")
    piece("light", Vector3(x,y+.386,z),Vector3(.36,.042,.20),"ffeb96")
    if x > 0 or z < 0:
        return
    var light = OmniLight3D.new()
    light.position = frame * Vector3(x,y+.31,z)
    light.light_color = Color("ffce7f")
    light.light_energy = .4
    light.omni_range = 1.64
    add_child(light)


func papers(x,y,z):
    block(x,y+.025,z,.46,.05,.33,VELLUM,.22)
    for n in 4:
        block(x,y+.054,z-.07+.05*n,.29,.004,.009,WALNUT,.22)


func typewriter(x,z):
    block(x,.86,z,.48,.11,.34,EBONY)
    block(x,.97,z+.105,.5,.11,.11,EBONY)
    block(x,1.099,z+.133,.35,.22,.018,VELLUM)
    for n in 8:
        for row in 2:
            disc(x-.17+n*.05,.917,z-row*.068,.016,.017,BRASS)


func plant(x,z):
    disc(x,.237,z,.225,.46,"a46040")
    disc(x,.44,z,.246,.07,BRASS)
    for n in 11:
        var a = n*2.4
        var p = Vector3(x,.44,z)
        var q = p + Vector3(cos(a)*.41,rng.randf_range(.48,1.24),sin(a)*.41)
        rod(p,q,.022,"425631")
        piece("sphere",q,Vector3(.21,.72,.17),["6f873a","577040","45754c"][n%3],
            Basis(Quaternion(Vector3.UP,(q-p).normalized())))


func person(x,z,yaw,id,seated):
    var old = frame
    frame = frame * Transform3D(Basis(Vector3.UP,yaw),Vector3(x,.03,z))
    var skin = SKINS[id%4]
    var suit = SUITS[id%6]
    var hair = [EBONY,"41231a","bc8148","271617"][id%4]
    var hip = .53 if seated else .91
    if seated:
        block(0,.43,0,.51,.081,.46,OAK)
        block(0,.735,-.23,.51,.57,.086,"263932")
        for s in [-1,1]:
            for t in [-1,1]:
                block(.202*s,.209,.18*t,.044,.418,.044,WALNUT)
    for s in [-1,1]:
        var a = Vector3(.102*s, hip,0)
        var b = Vector3(.116*s,.46,.374 if seated else -.023*s)
        var c = Vector3(b.x,.089,b.z+.033)
        rod(a,b,.088,"30282a")
        oval(b.x,b.y,b.z,.162,.161,.161,"30282a")
        rod(b,c,.069,"30282a")
        oval(c.x,.054,c.z+.076,.143,.11,.274,EBONY)
        var shoulder = Vector3(.204*s,hip+.407,.051)
        var elbow = Vector3(.247*s,hip+(.215 if seated else .164),.167)
        var hand = Vector3(.171*s,hip+(.34 if seated else .26),.451 if seated else .376)
        rod(shoulder,elbow,.076,suit)
        oval(elbow.x,elbow.y,elbow.z,.148,.148,.148,suit)
        rod(elbow,hand,.061,suit)
        oval(hand.x,hand.y,hand.z,.112,.121,.135,skin)
    oval(0,hip+.232,.023,.456,.62,.311,suit)
    oval(0,hip+.395,.031,.525,.22,.303,suit)
    oval(0,hip+.419,.141,.189,.19,.096,VELLUM)
    block(0,hip+.346,.183,.044,.207,.028,"632e21")
    disc(0,hip+.533,.06,.071,.143,skin)
    oval(0,hip+.678,.089,.239,.293,.254,skin)
    oval(0,hip+.712,.049,.279,.259,.274,hair)
    oval(0,hip+.779,.117,.261,.143,.165,hair)
    oval(0,hip+.655,.216,.04,.056,.049,skin)
    if id%2:
        oval(0,hip+.686,-.055,.197,.196,.157,hair)
    frame = old
