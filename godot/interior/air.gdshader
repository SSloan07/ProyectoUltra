shader_type spatial;
render_mode unshaded, blend_add, depth_draw_never, cull_disabled, fog_disabled;

uniform bool dust = false;
uniform float seconds = 0.0;

void vertex() {
    vec3 p = MODEL_MATRIX[3].xyz;
    if (dust) {
        float offset = p.x + p.y * 7.4 + p.z * 3.3;
        p.x += .12 * sin(.6 * seconds + offset);
        p.y += .07 * cos(.7 * seconds + offset * .17);
        p.z += .06 * sin(.4 * seconds - offset);
    }
    vec3 camera = (VIEW_MATRIX * vec4(p, 1.)).xyz;
    vec2 size = vec2(length(MODEL_MATRIX[0].xyz),length(MODEL_MATRIX[1].xyz));
    camera.xy += VERTEX.xy * size;
    camera.z += dust ? 0. : .105 * min(size.x, size.y);
    POSITION = PROJECTION_MATRIX * vec4(camera, 1.);
}
void fragment() {
    vec2 point = UV * 2. - 1.;
    float d = dot(point,point);
    float glow = max(0.,1.-d);
    ALBEDO = COLOR.rgb;
    ALPHA = COLOR.a * (dust ? glow * glow : glow * glow / (1. + d * 11.));
}
