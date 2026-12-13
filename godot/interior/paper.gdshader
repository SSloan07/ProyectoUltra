shader_type spatial;
render_mode diffuse_lambert, specular_disabled;

// Abanicos de latón sobre una base mate, a escala de la pared.
varying vec2 panel;

void vertex() {
    panel = VERTEX.xy * vec2(length(MODEL_MATRIX[0].xyz), length(MODEL_MATRIX[1].xyz));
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
    float shade = .72 + .28 * sin(UV.y * PI);
    ALBEDO = mix(COLOR.rgb, vec3(.89,.67,.36), .18 * ink) * shade;
    ROUGHNESS = .91;
}
