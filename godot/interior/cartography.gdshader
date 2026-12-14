shader_type spatial;
render_mode diffuse_burley;
#include "res://interior/patina.gdshaderinc"
uniform sampler2D coast : filter_linear_mipmap, repeat_enable;
varying vec3 sphere;

void vertex() {
    sphere = VERTEX;
}

void fragment() {
    vec3 p = normalize(sphere);
    vec2 geo = vec2(.5+atan(p.x,p.z)/TAU,.5-asin(clamp(p.y,-1.,1.))/PI);
    float land = texture(coast,geo).r;
    float age = patina(geo*vec2(5.,3.),vec2(.5,.0)).g;
    vec3 sea = vec3(.14,.323,.301);
    vec3 earth = vec3(.84,.65,.383);
    vec3 map = mix(sea,earth,land)*(.60+1.56*age);
    map *= 1.-1.65*land*(1.-land);
    vec2 grid = geo*vec2(24.,12.);
    vec2 dist = abs(fract(grid+.5)-.5);
    float line = min(dist.x,dist.y);
    float print = smoothstep(.005,.01+fwidth(line),line);
    ALBEDO = mix(vec3(.54,.403,.21),map,.3+.70*print);
    ROUGHNESS = .43+.29*age;
    SPECULAR = .43;
}
