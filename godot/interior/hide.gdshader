shader_type spatial;
render_mode cull_disabled, diffuse_burley;
#include "res://interior/patina.gdshaderinc"

uniform bool velvet;
uniform vec3 tint : source_color = vec3(1.);
varying vec2 face;

void vertex() {
    vec3 real = vec3(length(MODEL_MATRIX[0].xyz),length(MODEL_MATRIX[1].xyz),length(MODEL_MATRIX[2].xyz));
    vec3 p = real*VERTEX;
    face = abs(NORMAL.y)>.5 ? p.xz : (abs(NORMAL.x)>.5 ? p.zy : p.xy);
    if (velvet) face = VERTEX.xy;
}
void fragment() {
    vec3 pigment = COLOR.rgb*tint;
    if (velvet) {
        float nap = tweed(face*2.3);
        ALBEDO = pigment * (.68+.25*nap);
        ROUGHNESS = .83;
        RIM = .27;
        RIM_TINT = .81;
    } else {
        vec3 worn = patina(face*2.63+.47,vec2(.5,0.));
        float grain = clamp(1.+(worn.g-.244)*2.14,.47,1.78);
        ALBEDO = pigment*grain;
        ROUGHNESS = .36+.22*worn.r;
        SPECULAR = .39;
    }
}
