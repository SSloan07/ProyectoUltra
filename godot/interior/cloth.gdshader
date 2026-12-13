shader_type spatial;
render_mode cull_disabled, diffuse_burley;
uniform sampler2D weave : source_color, filter_linear_mipmap_anisotropic;
uniform vec3 fabric : source_color;
uniform bool blouse;
uniform bool pinstripe;

void fragment() {
    vec3 base = texture(weave,UV).rgb;
    float yarn = dot(base, vec3(.3,.52,.18));
    float collar = smoothstep(.46,.67,yarn);
    vec3 wool = yarn * fabric * (blouse ? 2.25 : 4.45);
    if (blouse) {
        // Conservar los bordes del motivo tejido y los botones de nácar.
        wool = mix(wool, fabric * .44, smoothstep(.025,.15,base.r-base.g));
        wool = mix(wool, vec3(.82,.75,.61), collar*.66);
    } else {
        if (pinstripe) {
            float fine = (1.0-smoothstep(.0,.11,abs(fract(UV.x * 132.0)-.5)));
            wool += vec3(.044,.038,.026) * fine * (1.0-smoothstep(.10,.65,fwidth(UV.x)*132.0));
        }
        wool = mix(wool,base,clamp(collar + abs(base.b-base.r)*4.0,0.0,1.0));
    }
    ALBEDO = wool;
    SPECULAR = .24;
    ROUGHNESS = .84;
    RIM = .16;
    RIM_TINT = .45;
}
