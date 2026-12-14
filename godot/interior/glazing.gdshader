shader_type spatial;
render_mode unshaded, fog_disabled;

uniform sampler2D panorama : source_color, filter_linear_mipmap, repeat_disable;
uniform sampler2D surfaces : source_color, filter_linear_mipmap;
varying vec3 pane;

void vertex() {
    pane = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
    // Vista cilíndrica distante y cristal en primer término. La vista cambia
    // al moverse y las imperfecciones permanecen ancladas a cada hoja.
    vec3 look = normalize(pane - CAMERA_POSITION_WORLD);
    vec3 ray = 27. * look / max(.08, length(look.xz)) + CAMERA_POSITION_WORLD - vec3(0.,1.45,0.);
    vec2 uv = vec2(.518 - atan(ray.z,-ray.x)*.313, .482 - atan(ray.y,length(ray.xz))*.968);
    vec2 surface = pane.zy * vec2(.44,.54);
    vec2 sample_uv = .51 + .48 * abs(fract(surface*.5)*2.-1.);
    vec2 marks = texture(surfaces, sample_uv).rg - vec2(.67,.61);
    vec3 view = texture(panorama, uv + marks*.004).rgb;
    vec2 grid = abs(fract((pane.zy-vec2(0.,1.37))/vec2(.561,.58))-.5);
    float dirt = smoothstep(.35,.54,max(grid.x,grid.y));
    float glare = .22 + .26*pow(1.+look.x,3.) + smoothstep(.01,.52,look.y)*.24;
    vec3 cloud = vec3(.82,.907,.927);
    vec3 town = mix(view*vec3(.92,1.015,1.14),cloud,glare);
    float haze = max(0., .36*look.y) + marks.y*.20;
    ALBEDO = (town + haze) * (1. - dirt * (.10 + marks.x*.38));
}
