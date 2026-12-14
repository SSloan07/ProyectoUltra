shader_type spatial;
render_mode diffuse_burley;

#include "res://interior/patina.gdshaderinc"

varying vec2 grain;
varying vec2 panel_size;
varying vec2 location;
varying float height;
void vertex() {
    vec3 s = vec3(length(MODEL_MATRIX[0].xyz), length(MODEL_MATRIX[1].xyz), length(MODEL_MATRIX[2].xyz));
    vec3 p = VERTEX * s + MODEL_MATRIX[3].xyz;
    vec2 axis = abs(NORMAL.y) > .5 ? s.xz : (abs(NORMAL.x) > .5 ? s.zy : s.xy);
    panel_size = axis;
    height = (MODEL_MATRIX*vec4(VERTEX,1.)).y;
    vec2 uv = abs(NORMAL.y) > .5 ? p.xz : (abs(NORMAL.x) > .5 ? p.zy : p.xy);
    location = abs(NORMAL.y) > .5 ? VERTEX.xz : (abs(NORMAL.x) > .5 ? VERTEX.zy : VERTEX.xy);
    grain = (axis.x > axis.y ? uv : uv.yx) * vec2(1.21,1.58);
}
void fragment() {
    vec3 source = patina(grain, vec2(0.));
    float ring = dot(source,vec3(.54,.39,.07));
    float knot = clamp(1.0 + 3.38*(ring-.316),.42,1.58);
    vec2 edge = (.5 - abs(location))*panel_size;
    float bevel = min(edge.x,edge.y);
    float chamfer = 1.0 - smoothstep(.0,.006+fwidth(bevel),bevel);
    float occlusion = mix(.59,1.,smoothstep(.0,.41,height));
    occlusion *= mix(1.,.72,smoothstep(3.26,3.83,height));
    float polish = .69+.31*smoothstep(.0,.048,bevel);
    vec3 walnut = mix(COLOR.rgb,vec3(dot(COLOR.rgb,vec3(.47,.37,.16))),.21);
    ALBEDO = walnut * (knot*polish + .46*chamfer) * occlusion;
    ROUGHNESS = clamp(.62 - .5 * ring - .06 * chamfer,.29,.75);
    SPECULAR = .43;
}
