extends "res://scenery.gd"
## Ebanistería, útiles de oficina y apliques. La cara del cajón mira a +Z.


func _drawer(x,y,z,w,h):
    panel(x,y,z,w,h,.032,OAK)
    panel(x,y,z+.021,w-.045,h-.037,.018,NUT)
    box(x,y+.02,z+.035,.10,.034,.008,GOLD)
    box(x,y+.02,z+.04,.078,.021,.005,PAPER)
    for s in [-1,1]:
        rod(Vector3(x+.05*s,y-.023,z+.021),Vector3(x+.05*s,y-.023,z+.064),.008,GOLD,"brass")
    rod(Vector3(x-.058,y-.023,z+.064),Vector3(x+.058,y-.023,z+.064),.009,GOLD,"brass")


func filing_cabinet(x,z,angle):
    var original := frame
    frame *= at(x,0,z,angle)
    collision(0,0,1.36,.54)
    shade(0,.009,0,2.4,1.02)
    panel(0,.52,0,1.34,1.04,.49,NUT)
    panel(0,.05,0,1.39,.10,.54,EDGE)
    panel(0,1.065,0,1.42,.066,.57,OAK)
    for row in 5:
        for column in 4:
            _drawer((column-1.5)*.32,.196+row*.182,.254,.297,.166)
    if x>4.:
        _trays(-.33,1.10,.0)
        if z>0.: _photo(.32,1.1,0.,.26)
        else: stationery(.24,1.10,-.03)
    elif x<0.:
        _photo(-.41,1.10,0.,.19)
        _trays(.31,1.10,.0)
    else:
        _trays(-.36,1.10,.0)
        telephone(.25,1.10,.0)
    frame = original


func radiator(x):
    var original := frame
    frame *= at(x,0,0)
    shade(0,.014,.267,2.21,.671)
    for side in [-1,1]:
        brass(.62*side,.12,.23,.039,.24,"363632")
        brass(.62*side,.036,.23,.059,.054,"413e35")
        brass(.833*side,.43,.23,.019,.529,"755236")
    for y in [.189,.704]:
        rod(Vector3(-.85,y,.23),Vector3(.85,y,.23),.041,"413c34","brass")
    for i in range(-10,11):
        brass(.072*i,.451,.232,.033,.553,"363632")
        panel(.072*i,.451,.245,.026,.602,.122,"5b5649","metal")
        for y in [.167,.733]:
            ball(.072*i,y,.243,.067,.083,.139,"524e44","knob")
    brass(.841,.793,.235,.017,.169,"996832")
    piece("ring",Vector3(.841,.882,.235),Vector3(.068,.081,.068),"8a3426")
    frame = original


func _trays(x,y,z):
    var original := frame
    frame *= at(x,y,z,.05)
    shade(0,.002,0,.71,.62)
    for level in 3:
        var h := .014+level*.073
        panel(0,h,0,.365,.014,.28,NUT)
        for side in [-1,1]:
            panel(.177*side,h+.029,0,.012,.069,.28,OAK)
        var top := h+.026
        for j in range(3-level):
            box(-.022+j*.013,top+j*.01,.026,.284,.011,.226,
                ["b7966a","d7bf93","b9a27f"][j],.028-j*.033)
        document(4,Vector3(-.022,top+.007+(2-level)*.01,.04),.209,
                 Basis(Vector3.UP,1.46)*Basis(Vector3.RIGHT,-PI*.5))
    frame = original


func _photo(x,y,z,angle):
    var original := frame
    frame *= at(x,y,z,angle)
    shade(0,.002,0,.334,.192)
    panel(0,.118,0,.19,.236,.022,NUT)
    panel(0,.118,.014,.18,.222,.006,GOLD,"metal")
    box(0,.118,.019,.173,.215,.003,"f3e0c4")
    document(3,Vector3(0,.118,.022),.151,Basis.IDENTITY)
    rod(Vector3(0,.15,-.01),Vector3(0,.01,-.106),.009,NUT,"stem")
    frame = original


func _tea(x,y,z):
    var original := frame
    frame *= at(x,y,z,-.4)
    shade(0,.003,0,.261,.261)
    rod(Vector3(0,.004,0),Vector3(0,.013,0),.078,"d6c9a7")
    rod(Vector3(0,.012,0),Vector3(0,.079,0),.046,"fff0cc")
    rod(Vector3(0,.079,0),Vector3(0,.081,0),.042,"502b17")
    piece("ring",Vector3(0,.081,0),Vector3(.047,.021,.047),GOLD)
    piece("ring",Vector3(.05,.051,0),Vector3(.022,.048,.024),"fff1d2",
        Basis(Vector3.RIGHT,PI*.5))
    frame = original


func library(x,z,angle,w := 1.68):
    var original := frame
    frame *= at(x,0,z,angle)
    collision(0,0,w,.38)
    shade(0,.01,.14,w*1.65,1.25)
    panel(0,1.5,-.165,w,2.94,.04,"1e100d")
    for edge in [-1,1]:
        panel(edge*(w-.078)*.5,1.52,0,.08,2.84,.39,NUT)
        panel(edge*(w-.078)*.5,1.52,.202,.053,2.79,.023,OAK)
        box(edge*(w-.078)*.5,1.52,.215,.007,2.79,.004,GOLD)
        panel(edge*(w-.152)*.25,.385,.027,(w-.17)*.5,.68,.31,NUT)
        panel(edge*(w-.152)*.25,.384,.19,(w-.39)*.5,.53,.025,OAK)
        ball(edge*.056,.45,.215,.045,.045,.045,GOLD,"knob")
    for row in 7:
        var level := .74 + row*.365
        panel(0,level,.01,w-.08,.039,.37,OAK)
        if row == 6: break
        var shelf := (row + int(absf(x*3)+absf(z*7)) + (3 if z<0 else 0))%4
        piece("books", Vector3(0,level+.182,.147), Vector3(w-.145,.331,1.0),
            Color((shelf+.5)*.25, float((row+int(x))%3==0),rng.randf_range(.70,.94)))
    for i in 3:
        panel(0,2.95+.043*i,0,w+.03*i,.05,.43+.022*i,OAK if i%2 else NUT)
    panel(0,.061,0,w+.04,.119,.42,EDGE)
    frame = original


func _chair():
    for s in [-1,1]:
        for t in [-1,1]:
            panel(.238*s,.214,.216*t,.043,.417,.043,NUT)
            brass(.238*s,.038,.216*t,.029,.063)
        panel(s*.234,.74,-.223,.043,.68,.043,NUT)
        panel(s*.258,.67,-.008,.044,.044,.48,OAK)
        brass(.258*s,.56,.195,.018,.22)
    panel(0,.421,0,.545,.086,.50,LEATHER,"leather")
    panel(0,.764,-.223,.454,.48,.081,"5f2a1b","leather")
    for side in [-1,1]:
        ball(.237*side,1.078,-.223,.066,.084,.066,GOLD,"knob")
        for i in 6:
            ball(.185*side,.611+.068*i,-.176,.014,.014,.012,GOLD,"knob")
    panel(0,1.042,-.224,.48,.057,.064,NUT)
    shade(0,.012,0,.96,1.10)


func banker(x,y,z):
    var original := frame
    frame *= at(x,y,z)
    shade(0,.003,0,.38,.27)
    brass(0,.014,0,.102,.022,"916439")
    brass(0,.033,0,.079,.017)
    brass(0,.167,0,.015,.275)
    for h in [.056,.088,.248]:
        brass(0,h,0,.025,.016)
    for s in [-1,1]:
        rod(Vector3(0,.236,0),Vector3(.147*s,.27,0),.009,GOLD,"brass")
        rod(Vector3(.147*s,.27,0),Vector3(.147*s,.345,0),.008,GOLD,"brass")
        ball(.145*s,.345,0,.033,.033,.033,GOLD,"knob")
    # Pantalla verde, difusor opal y tirador de cadena.
    ball(0,.356,0,.293,.122,.178,"ffffff","glass")
    ball(0,.297,0,.269,.028,.159,"ffedb2","opal")
    rod(Vector3(.105,.319,0),Vector3(.105,.181,0),.002,GOLD,"stem")
    ball(.105,.177,0,.012,.018,.012,GOLD)
    shade(0,.003,.013,.89,.74,"ffbd4d60")
    halo(0,.272,0,.647,"ffb0574d")
    bulb(0,.22,0,1.29,1.18)
    frame = original


func stationery(x,y,z):
    for i in 3:
        box(x+.008*i,y+.005+i*.004,z,.217,.006,.275,PAPER,.06*i)
    document(rng.randi_range(0,5),Vector3(x+.016,y+.017,z),.216,
             Basis(Vector3.UP,.12)*Basis(Vector3.RIGHT,-PI*.5))
    var pen := Vector3(x-.124,y+.013,z+.02)
    rod(pen,pen+Vector3(-.046,0,.119),.006,BLACK,"stem")
    rod(pen,pen+Vector3(.005,0,-.016),.004,GOLD,"brass")


func _typewriter():
    shade(0,.002,0,.64,.49)
    box(0,.029,0,.38,.046,.312,BLACK)
    box(0,.084,.069,.365,.108,.14,"1b1d1c")
    box(0,.136,.128,.236,.03,.016,GOLD)
    for row in 3:
        for j in 10:
            var x := (j-4.5)*.031 + (row%2)*.008
            var z := row*.04-.112
            brass(x,.058+row*.011,z,.012,.02,"353533")
            brass(x,.071+row*.011,z,.009,.006,PAPER)
    box(0,.058,-.151,.21,.014,.014,EDGE)
    rod(Vector3(-.193,.17,.104),Vector3(.193,.17,.104),.028,BLACK)
    for s in [-1,1]:
        rod(Vector3(.191*s,.17,.104),Vector3(.218*s,.17,.104),.019,GOLD,"brass")
    piece("box",Vector3(0,.235,.091),Vector3(.21,.162,.004),PAPER,Basis(Vector3.RIGHT,.24))
    for j in 4:
        box(-.006,.277-.013*j,.102-.0031*j,.155-j*.005,.002,.002,"735d43")


func telephone(x,y,z):
    var original := frame
    frame *= at(x,y,z,-.35)
    shade(0,.002,0,.48,.36)
    ball(0,.036,0,.27,.081,.247,BLACK)
    brass(0,.067,0,.073,.012,"ad8749")
    brass(0,.077,0,.045,.012,BLACK)
    for i in 10:
        var a := i*.553
        brass(.057*cos(a),.077,.057*sin(a),.009,.006,BLACK)
    brass(0,.18,-.07,.027,.30,"694627")
    for v in [.116,.29,.32]:
        brass(0,v,-.07,.036,.017)
    rod(Vector3(0,.32,-.07),Vector3(0,.351,.036),.037,BLACK)
    rod(Vector3(0,.352,.036),Vector3(0,.36,.063),.068,BLACK)
    rod(Vector3(0,.36,.063),Vector3(0,.366,.068),.049,"332727")
    rod(Vector3(0,.264,-.07),Vector3(.092,.264,-.07),.011,GOLD,"brass")
    brass(.086,.203,-.07,.027,.14,BLACK)
    brass(.086,.135,-.07,.044,.042,BLACK)
    frame = original


func desk(x,z,angle,variant,with_chair := true):
    var original := frame
    frame *= at(x,0,z,angle)
    var top := .782
    collision(0,.649,1.76,.82)
    if with_chair:
        collision(0,0,.59,.56)
        _chair()
    shade(0,.012,.65,2.92,1.77)
    for s in [-1,1]:
        shade(.632*s,.013,.65,1.04,1.24,"160c09dc")
        panel(.632*s,.371,.65,.413,.712,.649,NUT)
        for i in 3:
            _drawer(.632*s,.19+i*.196,.975,.384,.182)
        panel(.632*s,.06,.65,.449,.107,.703,EDGE)
        for t in [-1,1]:
            panel(.632*s+.18*t,.378,1.005,.037,.61,.027,OAK)
    panel(0,.527,.956,.874,.356,.049,"46271c")
    panel(0,.695,.66,1.672,.088,.738,NUT)
    panel(0,top-.048,.65,1.738,.011,.791,GOLD,"metal")
    panel(0,top-.022,.65,1.76,.044,.82,OAK)
    box(0,top+.003,.558,1.02,.005,.49,"bc8642")
    panel(0,top+.006,.558,1.01,.005,.48,"193e33","leather")
    banker(-.619,top,.77)
    if variant%3!=1:
        _tea(.604,top,.376)
    if variant%3==1:
        _photo(.354,top+.009,.732,-.28)
    elif variant%3==0:
        document(2,Vector3(.342,top+.012,.598),.204,
                 Basis(Vector3.UP,.183)*Basis(Vector3.RIGHT,-PI*.5))
    var base := frame
    frame *= at(0,top+.009,.478)
    if variant%3 == 0:
        _typewriter()
    else:
        stationery(0,0,.025)
    frame = base
    if variant%2:
        telephone(.638,top,.756)
    else:
        for j in 3:
            var angle_book := j*.059
            box(.618,top+.025+.048*j,.70,.215,.046,.297,BOOKS[(variant+j)%8],angle_book)
            box(.618,top+.025+.048*j,.694,.217,.034,.279,"cbac78",angle_book)
    box(-.355,top+.014,.754,.103,.025,.067,BLACK)
    ball(-.355,top+.053,.754,.063,.063,.063,"283a3e")
    rod(Vector3(-.355,top+.061,.754),Vector3(-.388,top+.187,.762),.006,GOLD,"brass")
    frame = original


func fern(x,z):
    var original := frame
    frame *= at(x,0,z)
    collision(0,0,.61,.61)
    shade(0,.011,0,1.17,1.17)
    brass(0,.251,0,.226,.448,"73402b")
    for h in [.043,.082,.422,.467]:
        brass(0,h,0,.245,.029,GOLD)
    brass(0,.476,0,.218,.018,EDGE)
    for i in 23:
        var angle := i*2.4
        var height := rng.randf_range(.57,1.3)
        var reach := rng.randf_range(.31,.71)
        var previous := Vector3.ZERO
        for j in 8:
            var t := j / 7.0
            var point := Vector3(cos(angle)*reach*t*t,.47+sin(2.33*t)*height,sin(angle)*reach*t*t)
            if j>0: rod(previous,point,.005,"435b30","stem")
            if j>=2:
                var size := .26 * (1.2-absf(.5-t))
                for s in [-1,1]:
                    var a: float = -angle+1.0*s
                    var tip := point+Vector3(cos(a)*size*.5,-.051,-sin(a)*size*.5)
                    var axis := Basis(Vector3.UP,a)*Basis(Vector3.BACK,-.39)
                    piece("leaf",tip,Vector3(size,.018,.057),
                         ["315332","435d2d","3e6735","264233"][i%4],axis)
            previous = point
    frame = original
