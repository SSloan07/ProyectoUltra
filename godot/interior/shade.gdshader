shader_type spatial;
render_mode unshaded, blend_mix, cull_disabled, depth_draw_never, fog_disabled;

void fragment() {
    float falloff = max(1.0 - length(UV - vec2(.5))*2.0, 0.0);
    ALBEDO = COLOR.rgb;
    ALPHA = smoothstep(.0, .91, falloff) * COLOR.a;
}
