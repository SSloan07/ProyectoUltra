shader_type spatial;
render_mode cull_disabled, diffuse_burley;
#include "res://interior/patina.gdshaderinc"

uniform vec3 dye : source_color;
varying vec2 weave;

void vertex() {
    weave = vec2(VERTEX.x,-VERTEX.z)*6.1;
}

void fragment() {
    float seam = min(fract(UV.x),1.-fract(UV.x));
    float piping = smoothstep(.0,.038,seam);
    float thread = smoothstep(.023,.038,seam)*(1.-smoothstep(.038,.059,seam));
    float edge = UV.x<0. ? smoothstep(.242,.267,UV.y) : 0.;
    float fleck = mix(1.,tweed(weave),.67);
    float fold = UV.x<0. ? 1.-.45*edge : .66+.31*piping+.22*thread;
    ALBEDO = dye*COLOR.rgb*fold*fleck;
    SPECULAR = .19;
    ROUGHNESS = .79;
    RIM = .12;
    RIM_TINT = .5;
}
