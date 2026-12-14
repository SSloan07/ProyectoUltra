extends RefCounted
## Solo cambia el tamaño del render 3D. El ratón y la interfaz web conservan
## las coordenadas y la resolución del visor incluso en pantallas de alta densidad.

const LIMITS := {"auto": 1360000., "save": 480000., "detail": 2400000.}
var mode := "auto"
var step := 0
var elapsed := 0.
var frames := 0
var spare := 0
var settle := 1.


func select(choice) -> bool:
    if not choice is String or not LIMITS.has(choice) or mode==choice:
        return false
    mode = choice
    step = 0
    restart()
    return true


func restart():
    frames = 0
    elapsed = 0.
    spare = 0
    settle = 1.


func factor() -> float:
    return 1.-.10*step


func scale_for(size: Vector2) -> float:
    var base := minf(1.,sqrt(LIMITS[mode]/maxf(1.,size.x*size.y)))
    return clampf(base*factor(),.25,1.)


func economical() -> bool:
    return mode=="save" or step>=2


func sample(dt: float) -> bool:
    # No reaccionar al cambio de sala, compilar un shader o volver a la pestaña.
    if mode!="auto" or dt<=0.: return false
    if dt>.5:
        restart()
        return false
    if settle>0.:
        settle -= dt
        return false
    elapsed += dt
    frames += 1
    if elapsed<2.: return false
    var fps := frames/elapsed
    elapsed = 0.
    frames = 0
    spare = spare+1 if fps>35. else 0
    var before := step
    if fps<26.:
        step = mini(3,step+1)
    elif spare>=3:
        step = maxi(0,step-1)
    if step==before: return false
    restart()
    return true
