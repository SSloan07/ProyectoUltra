extends "res://furnishings.gd"
## Objetos de época que identifican cada departamento antes de leer el rótulo.


func showcase(index: int):
    var original := frame
    var side := -1 if index in [1,3,5] else 1
    frame *= at(1.56*side,0,-.598,-.38*side)
    match index:
        0: _globe()
        1: _easel(false)
        2: _easel(true)
        3: _switchboard()
        4: _instruments()
        5: _archives()
        6: pass
    frame = original
    if index==6:
        frame *= at(-2.22,0,-1.82,.24)
        _globe()
        frame = original
    if index in [0,2,6]:
        _picture(2.585,4.277,PI)
        _picture(-2.585,4.277,PI)
    if index==5:
        _ladder(3.477,-3.12)


func _picture(x,z,yaw):
    var original := frame
    frame *= at(x,2.032,z,yaw)
    panel(0,0,.124,2.033,1.101,.156,EDGE)
    panel(0,0,.209,1.982,1.049,.048,GOLD,"metal")
    panel(0,0,.237,1.865,.966,.036,NUT)
    panel(0,0,.254,1.804,.938,.016,GOLD,"metal")
    var painting := MeshInstance3D.new()
    var canvas := QuadMesh.new()
    canvas.size = Vector2(1.753,.876)
    var material := StandardMaterial3D.new()
    material.albedo_texture = preload("res://interior/435973.jpg")
    material.uv1_offset = Vector3(.068,.188,0)
    material.uv1_scale = Vector3(.855,.556,1)
    canvas.material = material
    painting.mesh = canvas
    painting.transform = frame*at(0,0,.267)
    add_child(painting)
    frame = original


func _globe():
    collision(0,0,.814,.897)
    shade(0,.015,0,1.582,1.42)
    for i in 3:
        var a := i*TAU/3
        var foot := Vector3(.349*sin(a),.035,.349*cos(a))
        rod(foot,foot*.81+Vector3.UP*.689,.044,NUT)
        rod(foot*.941+Vector3.UP*.223,Vector3(0,.17,0),.024,OAK)
        ball(foot.x,.06,foot.z,.092,.101,.092,GOLD,"knob")
    brass(0,.699,0,.344,.08,"47301c")
    brass(0,.742,0,.356,.018)
    ball(0,1.18,0,.787,.787,.787,"173e3c")
    var coast := MeshInstance3D.new()
    coast.mesh = preload("res://interior/world.res")
    coast.transform = frame*Transform3D(Basis(Vector3.BACK,.32).scaled(Vector3.ONE*.398),
        Vector3(0,1.18,0))
    add_child(coast)
    for i in range(-3,4):
        var latitude := i*.094
        var r := sqrt(.396*.396-latitude*latitude)
        var b := Basis(Vector3.BACK,.32)
        piece("ring",Vector3(0,1.18,0)+b.y*latitude,Vector3(r,.045,r),GOLD,b)
    piece("ring",Vector3(0,1.18,0),Vector3(.461,.199,.461),GOLD,
        Basis(Vector3.UP,-.28)*Basis(Vector3.RIGHT,PI*.5))
    for s in [-1,1]:
        ball(-.126*s,1.18+.385*s,0,.056,.056,.056,GOLD,"knob")


func _easel(blueprint: bool):
    collision(0,0,1.284,.761)
    shade(0,.015,0,1.88,1.241)
    for s in [-1,1]:
        rod(Vector3(.472*s,.0,.213),Vector3(.064*s,2.11,0),.034,OAK)
    rod(Vector3(0,.0,-.398),Vector3(0,1.96,0),.039,NUT)
    panel(0,1.334,.085,1.234,1.11,.071,NUT)
    panel(0,.815,.176,1.306,.056,.224,OAK)
    if blueprint:
        box(0,1.334,.127,1.15,.99,.015,"244465")
        var line := "bbdded"
        for j in 3:
            var y := 1.048+j*.215
            box(0,y,.143,.857,.008,.006,line)
            box(0,y+.019,.143,.862,.005,.006,line)
            for i in range(-3,4):
                box(i*.114,y+.106,.14,.066,.117,.009,line)
                box(i*.114,y+.106,.148,.051,.103,.009,"244465")
                box(i*.114,y+.106,.155,.004,.103,.003,line)
        for s in [-1,1]:
            rod(Vector3(0,1.735,.151),Vector3(.469*s,1.638,.151),.007,line,"stem")
            box(.417*s,1.341,.143,.011,.595,.006,line)
        box(0,1.638,.143,.92,.009,.006,line)
        inscription("F A C H A D A    ·    I",0,.949,.16,.051)
        for i in 3:
            var from := Vector3(.676+.056*i,.02,.079)
            rod(from,from+Vector3(-.116,1.03+i*.114,0),.032,PAPER)
    else:
        box(0,1.334,.127,1.15,.99,.014,"885339")
        for i in 3:
            for j in 2:
                var x := (i-1)*.342
                var y := 1.139+j*.402
                box(x,y,.142,.259,.331,.008,PAPER)
                for k in 6:
                    box(x,y-.12+.026*k,.153,.136+.021*(k%3),.008,.007,"6c5033")
                box(x,y+.097,.153,.21,.08,.007,"b39469")
                ball(x,y+.138,.167,.027,.027,.026,"762817")
        for i in 2:
            rod(Vector3((i-1)*.342,1.28,.175),Vector3(i*.342,1.668,.175),.004,"922b1c","stem")


func _switchboard():
    collision(0,0,.956,.516)
    shade(0,.013,0,1.593,1.3)
    panel(0,.868,0,.886,1.69,.399,NUT)
    for i in 3:
        _drawer(0,.156+i*.191,.211,.787,.18)
    panel(0,1.166,.219,.826,1.017,.038,OAK)
    box(0,1.166,.246,.759,.977,.028,"242222")
    for i in range(-4,5):
        for j in 6:
            var pos := Vector3(i*.074,1.146+j*.079,.262)
            rod(pos,pos+Vector3.BACK*.017,.026,GOLD,"brass")
            rod(pos+Vector3.BACK*.015,pos+Vector3.BACK*.019,.016,BLACK,"tube")
        ball(i*.074,1.043,.271,.039,.039,.036,"ffca79" if i%3 else "893327",
             "opal" if i%3 else "knob")
        brass(i*.073,.78,.349,.013,.143)
        ball(i*.073,.849,.349,.037,.037,.037,BLACK)
    for i in 5:
        var last := Vector3((i-2)*.074,1.146+(i%3)*.158,.285)
        for j in range(1,13):
            var t := j/12.0
            var next := Vector3(last.x+.009,lerpf(1.146+(i%3)*.158,1.382,t)-.28*sin(PI*t),
                .285+.124*sin(PI*t))
            rod(last,next,.008,["301e17","993522","2e2824"][i%3],"stem")
            last = next
    panel(0,.689,.231,.931,.049,.543,OAK)
    panel(0,1.747,0,.942,.074,.482,OAK)
    phone_receiver()


func phone_receiver():
    rod(Vector3(-.503,1.294,.0),Vector3(-.503,1.569,.0),.031,BLACK)
    for h in [1.305,1.564]:
        rod(Vector3(-.509,h,.0),Vector3(-.434,h,.0),.046,BLACK)
        rod(Vector3(-.452,h,.0),Vector3(-.425,h,.0),.068,GOLD,"brass")


func _instruments():
    collision(0,0,1.083,.56)
    shade(0,.014,0,1.77,1.36)
    panel(0,.594,0,1.02,1.172,.514,NUT)
    for i in 3:
        _drawer(0,.187+i*.231,.251,.922,.21)
    panel(0,.952,.259,.956,.351,.044,"6e4633")
    for i in 7:
        var x := (i-3)*.126
        rod(Vector3(x,.982,.263),Vector3(x,.982,.309),.044,GOLD,"brass")
        ball(x,.981,.32,.065,.065,.044,BLACK)
        box(x,.85,.293,.067,.023,.011,PAPER)
    panel(0,1.18,0,1.089,.069,.622,OAK)
    for axis in [-1,1]:
        var center := Vector3(.248*axis,1.453,0)
        rod(center-Vector3.BACK*.205,center+Vector3.BACK*.104,.244,NUT)
        rod(center+Vector3.BACK*.105,center+Vector3.BACK*.118,.215,PAPER)
        piece("ring",center+Vector3.BACK*.121,Vector3(.233,.14,.233),GOLD,Basis(Vector3.RIGHT,PI/2))
        for i in range(-8,9):
            var tip := Vector3(sin(i*.23),cos(i*.23),0)
            rod(center+tip*.179+Vector3.BACK*.134,center+tip*.199+Vector3.BACK*.134,.004,BLACK,"stem")
        rod(center+Vector3.BACK*.137,center+Vector3(axis*.069,.133,.137),.007,"8b271a","stem")
        inscription("V" if axis>0 else "A",center.x,center.y-.082,.138,.069,BLACK)


func _archives():
    filing_cabinet(0,0,0.0)
    for i in 3:
        for level in 2:
            var x := (i-1)*.372
            var y := 1.213+level*.229
            box(x,y,0,.337,.225,.36,"846b4e" if i==1 else "b5966a")
            box(x,y+.095,0,.346,.048,.38,"705036")
            box(x,y,.182,.136,.063,.011,PAPER)
            box(x,y,.191,.081,.008,.011,"5b4a3c")


func _ladder(x,z):
    var original := frame
    frame *= at(x,0,z)
    collision(0,-.35,.73,1.069)
    for s in [-1,1]:
        rod(Vector3(.268*s,.021,.016),Vector3(.268*s,2.931,-.819),.039,OAK)
    for i in 9:
        var y := .267+i*.307
        panel(0,y,-.282*y,.558,.044,.107,OAK)
    frame = original
