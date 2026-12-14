shader_type spatial;
render_mode blend_add, depth_draw_never, unshaded, fog_disabled;

// Una pareja de vidrios por montura. El reflejo de los ventanales
// se desplaza sobre la curvatura del cristal al girar la cabeza.
void fragment() {
    vec2 p = UV*2.-1.;
    float r = dot(p,p);
    if (r > 1.) discard;
    vec2 surface = p + vec2(dot(VIEW,TANGENT),dot(VIEW,BINORMAL))*1.4;
    vec2 d = abs(surface+vec2(.51,.45));
    float panes = (1.-smoothstep(.24,.37,d.x))*(1.-smoothstep(.38,.52,d.y));
    panes *= smoothstep(.012,.044,d.x)*smoothstep(.01,.045,d.y);
    ALBEDO = vec3(.69,.83,.88);
    ALPHA = .009 + .024*r*r + panes*.086;
}
