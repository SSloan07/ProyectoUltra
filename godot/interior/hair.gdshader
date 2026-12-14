shader_type spatial;
render_mode cull_disabled, diffuse_burley;
uniform sampler2D locks : source_color, filter_linear_mipmap;
uniform vec3 tint : source_color;
uniform vec3 skin : source_color;
uniform bool brow = false;

void fragment() {
    vec4 swatch = texture(locks,UV);
    // La opacidad de cada pelo se conserva como pigmento. Una única
    // prueba de recorte permite que el mechón participe en la profundidad.
    float t = (brow ? (UV.x * 97. + UV.y * 36.) : (UV.x * 197.)) + 2.*cos(11. * UV.y + 6.*UV.x);
    float detail = 1.-smoothstep(.64,1.6,fwidth(t));
    float strand = (fract(sin(floor(t)*14.9)*716.4)-.5)*detail;
    if (brow) {
        float density = clamp(swatch.a*.96 + strand*.52,.0,1.);
        vec3 hairs = vec3(.135,.079,.047)*tint+swatch.rgb*.56;
        ALBEDO = mix(skin*.71,hairs,density);
        EMISSION = ALBEDO*.124;
    } else {
        float sheen = pow(1.-abs(dot(NORMAL,VIEW)),1.84);
        ALBEDO = (swatch.rgb*1.25+.024)*tint*(1.+strand*.49);
        ALBEDO += vec3(.049,.043,.037)*sheen;
        EMISSION = ALBEDO*.128;
        RIM = .134;
        RIM_TINT = .57;
    }
    ROUGHNESS = brow ? .86 : .55+.21*strand;
    SPECULAR = brow ? .08 : .26;
    ALPHA = swatch.a+.22*strand;
    ALPHA_SCISSOR_THRESHOLD = brow ? .123 : .24;
}
