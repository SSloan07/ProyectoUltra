shader_type spatial;
render_mode unshaded, fog_disabled, depth_draw_never, depth_test_disabled, cull_disabled;

// Una sola pasada sin buffers de normales ni movimiento. En la maqueta
// esta superficie no existe.
uniform sampler2D scene : hint_screen_texture, repeat_disable, filter_linear;
uniform sampler2D depth_map : hint_depth_texture, repeat_disable, filter_nearest;
uniform sampler2D irradiance : repeat_disable, filter_linear;
uniform float focus_distance = 0.;
uniform vec2 slope;
uniform bool economy = false;

void vertex() {
    POSITION = vec4(VERTEX.xy, 1., 1.);
}

// Intersección del segmento cámara-superficie con los tres haces paralelos
// que atraviesan la fachada. El coste no depende de la longitud del rayo.
vec2 project_window(vec3 p) {
    return p.yz + (p.x + 5.2) * slope;
}

float beam(vec2 start, vec2 inv, float z, vec2 size) {
    vec2 base = vec2(2.09,z)-start;
    vec2 hit = base*inv;
    vec2 half_width = size*abs(inv);
    vec2 enter = hit-half_width;
    vec2 leave = hit+half_width;
    return max(0., min(1., min(leave.x, leave.y))-max(0., max(enter.x, enter.y)));
}

float smoke(vec3 from, vec3 to) {
    vec2 origin = project_window(from);
    vec2 direction = project_window(to)-origin;
    vec2 inv = sign(direction + vec2(.000001))/max(abs(direction),vec2(.00001));
    float total = 0.;
    for (int i=-1; i<=1; i++) {
        float z = float(i)*2.76;
        total += .5 * beam(origin,inv,z,vec2(.94,1.02));
        total += .5 * beam(origin,inv,z,vec2(.81,.82));
    }
    return total;
}

float luminance(vec3 c) {
    return dot(c,vec3(.255,.65,.095));
}

// Los 40 cortes de 104 x 88 celdas se precalculan a partir de las luminarias
// y muebles reales de la sala. Solo se necesitan dos lecturas bilineales.
vec2 lighting(vec3 p) {
    vec3 cell = (p+vec3(5.2,0.,4.4))*vec3(10.,40./3.85,10.);
    cell = clamp(cell,vec3(.5),vec3(103.5,39.5,87.5));
    vec2 level = min(floor(cell.y-.5)+vec2(0.,1.),vec2(39.));
    vec2 a = vec2(mod(level.x,8.),floor(level.x/8.));
    vec2 b = vec2(mod(level.y,8.),floor(level.y/8.));
    vec2 size = vec2(8.,5.);
    vec2 uv = cell.xz/vec2(104.,88.);
    vec2 field = mix(textureLod(irradiance,(a+uv)/size,0.).rg,
                     textureLod(irradiance,(b+uv)/size,0.).rg,fract(cell.y-.5));
    return vec2(1.71*field.r*field.r,field.g);
}

// Sombras de contacto para las patas de los muebles y los objetos móviles.
// Reconstruir los vecinos con la proyección evita otro pase de geometría.
float contact(sampler2D geometry, vec2 uv, vec3 p, vec3 normal, vec2 projection,
              vec2 linearize, float noise) {
    float radius = min(.315,-p.z*.069);
    vec2 reach = projection*.5*radius/-p.z;
    float angle = noise*TAU;
    vec2 direction = vec2(cos(angle),sin(angle));
    float shade = 0.;
    for (int i=0; i<7; i++) {
        direction = mat2(vec2(-.7374,.6755),vec2(-.6755,-.7374))*direction;
        vec2 step_uv = direction*(.103+.143*float(i));
        float d = textureLod(geometry,uv+step_uv*reach,0.).r;
        float ratio = -1./(p.z*(d*linearize.x+linearize.y));
        vec3 delta = p*(ratio-1.)+vec3(step_uv*radius*ratio,0.);
        float len = max(.001,length(delta));
        float weight = max(0.,1.-len/(1.54*radius));
        shade += max(0.,(dot(normal,delta)-.003)/len-.05)*weight;
    }
    return max(.52,1.-.222*shade);
}

// El plano del interlocutor se mantiene nítido. Las luces del fondo
// conservan más peso que el resto del decorado.
vec3 portrait(sampler2D source_image, vec2 uv, vec3 base, float depth, vec2 texel) {
    float coc = smoothstep(.15,1.65,depth-focus_distance);
    if (coc<.002) return base;
    vec2 disk = texel * coc * 2.58;
    vec2 offset = vec2(.256,.076);
    vec3 result = base;
    float weights = 1.;
    for(int i=0; i<10; i++) {
        offset = mat2(vec2(-.7374,.6755),vec2(-.6755,-.7374))*offset;
        vec3 tap = textureLod(source_image,uv+offset*sqrt(1.5+float(i)*1.3)*disk,0.).rgb;
        float weight = 1.+1.6*smoothstep(.58,1.,luminance(tap));
        result += weight*tap;
        weights += weight;
    }
    return result/weights;
}

void fragment() {
    vec2 uv = SCREEN_UV;
    float depth = textureLod(depth_map,uv,0.).r;
    vec3 ndc = vec3(uv,depth)*2.-1.;
    vec4 v = INV_PROJECTION_MATRIX * vec4(ndc,1.);
    vec3 pos = v.xyz/v.w;
    vec3 end = (INV_VIEW_MATRIX * vec4(pos,1.)).xyz;
    vec3 dx = dFdx(end);
    vec3 dy = dFdy(end);
    vec3 n = cross(dx,dy);
    n *= inversesqrt(max(1.e-18,dot(n,n)));
    if (dot(n,CAMERA_POSITION_WORLD-end)<0.) n = -n;
    vec2 volume = lighting(end+n*.095);
    vec2 px = 1./VIEWPORT_SIZE;
    vec3 color = textureLod(scene,uv,0.).rgb;
    float exposure = luminance(color);
    float grain = fract(52.982*fract(dot(FRAGCOORD.xy,vec2(.06711,.005837))));
    if (focus_distance > 0. && !economy) {
        color = portrait(scene,uv,color,-pos.z,px * (VIEWPORT_SIZE.y/720.));
    }
    // Atenuar solo las aristas de alto contraste, sin emborronar la veta.
    float edge = smoothstep(.16,.68,fwidth(exposure));
    if (edge>0. && !economy && (focus_distance==0. || -pos.z<focus_distance+.2)) {
        vec3 pair = textureLod(scene, uv+px*.46,0.).rgb + textureLod(scene, uv-px*.46,0.).rgb;
        color = mix(color, pair*.5, .47*edge);
    }
    float occlusion = 1.-.74*volume.g;
    if (focus_distance==0. && !economy) {
        vec2 depth_params = vec2(2.*INV_PROJECTION_MATRIX[2].w,
                                 INV_PROJECTION_MATRIX[3].w-INV_PROJECTION_MATRIX[2].w);
        occlusion *= contact(depth_map,uv,pos,mat3(VIEW_MATRIX)*n,
                            vec2(PROJECTION_MATRIX[0].x,PROJECTION_MATRIX[1].y),depth_params,grain);
    }
    float pool = volume.r * (1.-.95*smoothstep(.41,.73,exposure));
    color *= occlusion;
    color += (color+.064)*vec3(1.82,.969,.372)*pool;
    float tone = luminance(color);
    color = mix(vec3(tone),color,.81);
    // Negros de carbón, luz de día fría y prácticos de tungsteno.
    color = max(vec3(0.),(color-.059)*1.108);
    color = color/(1.+max(color-.68,vec3(0.))*.35);
    color += vec3(.013,.027,.033)*(1.-smoothstep(.02,.64,tone));
    color *= mix(vec3(.9,1.01,1.045),vec3(1.075,1.,.918),smoothstep(.12,.82,tone));
    float span = min(14.,length(pos));
    float facing = clamp(dot(normalize(end-CAMERA_POSITION_WORLD),normalize(vec3(-1.,slope))),0.,1.);
    float fog = .0068*span;
    float rays = smoke(CAMERA_POSITION_WORLD,end) * span;
    fog += rays * (.027 + .05*pow(facing,3.)) * clamp(.97-.103*end.x,.55,1.5);
    color = mix(color,vec3(.71,.808,.827),min(.40,fog));
    vec2 p = uv-.5;
    float vignette = 1.-.53*dot(p,p);
    ALBEDO = color * vignette + (grain-.5)*.015;
}
