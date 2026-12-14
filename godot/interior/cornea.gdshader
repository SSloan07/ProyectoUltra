shader_type spatial;
render_mode cull_disabled, diffuse_burley;

uniform sampler2D eye_map : source_color, filter_linear_mipmap;
uniform vec3 iris : source_color;
uniform vec2 gaze;

void fragment() {
    vec2 center = UV.x > UV.y ? vec2(.706,.298) : vec2(.291,.711);
    vec2 delta = (UV-center-gaze)*8.6;
    float r = length(delta)*.945;
    vec4 base = texture(eye_map,UV-gaze);
    float pupil = smoothstep(.34,.48,r);
    float limbus = 1.-smoothstep(.79,1.,r);
    float filaments = dot(base.rgb,vec3(.63,.24,.13));
    vec3 ring = mix(vec3(.026,.016,.009),iris*(.501+filaments*.69),pupil*limbus);
    vec3 sclera = base.rgb*vec3(.85,.80,.79);
    vec3 pigment = mix(ring,sclera,smoothstep(.90,1.1,r));
    // Dos reflejos en la córnea. Se mantienen visibles a contraluz.
    vec2 bright = (delta-vec2(-.28,-.28))*vec2(1.28,.89);
    // Reflejo de la ventana partida en la córnea.
    float glint = 1.-smoothstep(.094,.155,max(abs(bright.x),abs(bright.y)));
    glint *= .39+.61*smoothstep(.0,.041,min(abs(bright.x),abs(bright.y)));
    glint += .39*(1.-smoothstep(.0,.092,length(delta-vec2(.41,-.17))));
    ALBEDO = pigment;
    EMISSION = pigment*.173+vec3(.81,.87,.92)*glint;
    SPECULAR = .51;
    ROUGHNESS = .22;
    ALPHA = base.a;
    ALPHA_SCISSOR_THRESHOLD = .6;
}
