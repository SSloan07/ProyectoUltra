shader_type spatial;
render_mode diffuse_burley;

uniform sampler2D veneer : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
varying vec2 grain;
varying vec2 panel_size;
varying float height;
void vertex() {
    vec3 s = vec3(length(MODEL_MATRIX[0].xyz), length(MODEL_MATRIX[1].xyz), length(MODEL_MATRIX[2].xyz));
    vec3 p = VERTEX * s + MODEL_MATRIX[3].xyz;
    vec2 axis = abs(NORMAL.y) > .5 ? s.xz : (abs(NORMAL.x) > .5 ? s.zy : s.xy);
    panel_size = axis;
    height = p.y;
    vec2 uv = abs(NORMAL.y) > .5 ? p.xz : (abs(NORMAL.x) > .5 ? p.zy : p.xy);
    grain = (axis.x > axis.y ? uv : uv.yx) * vec2(.84,1.3);
}
void fragment() {
    vec3 source = texture(veneer, grain).rgb;
    float ring = dot(source,vec3(.32,.57,.11));
    float knot = clamp(1.0 + 2.35 * (ring - .59),.38,1.44);
    vec2 edge = (.5 - abs(UV - .5)) * panel_size;
    float chamfer = 1.0 - smoothstep(.0,.004, min(edge.x,edge.y));
    float occlusion = mix(.59,1.,smoothstep(.0,.41,height));
    occlusion *= mix(1.,.72,smoothstep(3.26,3.83,height));
    ALBEDO = COLOR.rgb * (knot + .115 * chamfer) * occlusion;
    ROUGHNESS = clamp(.77 - .48 * ring,.32,.7);
    SPECULAR = .38;
}
