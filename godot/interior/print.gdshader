shader_type spatial;
render_mode diffuse_lambert;

uniform sampler2D atlas : source_color, filter_linear_mipmap_anisotropic, repeat_disable;
uniform bool library = false;

void fragment() {
    vec2 p = UV;
    float ao = 1.;
    if (library) {
        // Cuatro hileras de lomos con sombras bajo las baldas.
        p.y = (floor(COLOR.r*4.)+.007+UV.y*.986)*.25;
        p.x = mix(.012,.988,UV.x);
        if (COLOR.g > .5) p.x = 1. - p.x;
        ao = (.5+.5*smoothstep(.0,.51,UV.y)) * (.66+.34*smoothstep(0.,.13,1.-UV.y));
        ao *= .66+.34*smoothstep(0.,.067,min(UV.x,1.-UV.x));
    } else {
        p = (vec2(floor(COLOR.r*3.),floor(COLOR.g*2.))+.01+.98*UV)/vec2(3.,2.);
    }
    vec3 ink = texture(atlas,p).rgb;
    ALBEDO = ink * ao * COLOR.b;
    ROUGHNESS = library ? .61 : .93;
    SPECULAR = library ? .34 : .14;
}
