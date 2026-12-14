shader_type spatial;
render_mode diffuse_lambert, specular_disabled;
#include "res://interior/patina.gdshaderinc"
uniform bool ceiling = false;

// Abanicos de latón sobre una base mate, a escala de la pared.
varying vec2 panel;

void vertex() {
    vec3 p = (MODEL_MATRIX * vec4(VERTEX,1.)).xyz;
    panel = ceiling ? p.xz : vec2(p.x+p.z,p.y);
}
void fragment() {
    vec2 p = panel * 3.1;
    vec2 a = fract(p) - 0.5;
    vec2 b = fract(p + 0.5) - 0.5;
    vec2 f = dot(a,a) < dot(b,b) ? a : b;
    float arc = length(f + vec2(0.0,0.17));
    float line = abs(arc - .34);
    float rays = abs(sin(atan(f.x,f.y+.17) * 9.0)) * arc;
    float motif = min(line, max(rays, arc-.33));
    float ink = 1.0 - smoothstep(.002, .005 + fwidth(arc), motif);
    vec3 lime = patina(panel*.534,vec2(.5));
    float shade = clamp(1. + 1.32*(lime.g-.626),.66,1.21);
    if (ceiling) {
        vec2 beam = min(abs(abs(panel)-vec2(1.78,0.)),abs(abs(panel)-vec2(3.68,2.54)));
        shade *= .56+.44*smoothstep(.01,.38,min(beam.x,beam.y));
        ink = 0.;
    } else {
        shade *= .63+.37*smoothstep(.04,.79,min(panel.y-1.13,3.59-panel.y));
    }
    ALBEDO = mix(COLOR.rgb,vec3(.89,.67,.36), .17 * ink) * shade;
    ROUGHNESS = .91;
}
