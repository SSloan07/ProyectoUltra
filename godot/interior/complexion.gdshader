shader_type spatial;
render_mode cull_disabled, shadows_disabled;
#include "res://interior/patina.gdshaderinc"

uniform sampler2D skin : source_color, filter_linear_mipmap;
uniform sampler2D occlusion_map : filter_linear, repeat_disable;
uniform float whiskers;
uniform float maturity;
uniform bool makeup;
uniform bool brim;
uniform bool spectacles;
uniform float variation;

float oval(vec2 p, vec2 center, vec2 radii) {
    vec2 a = (p-center)/radii;
    return 1.-smoothstep(.0,1.,dot(a,a));
}

// Coordenadas del atlas de MakeHuman. Todas las marcas acompañan al
// esqueleto y a los morphs de párpados, boca y sonrisa de la cara.
void fragment() {
    vec3 base = texture(skin,UV).rgb;
    vec2 uv = vec2(UV.y*1024.-327.6, UV.x*349.);
    vec2 p = vec2(abs(uv.x), uv.y);
    float temple = oval(p, vec2(35.,194.),vec2(30.,24.));
    float lid = oval(p,vec2(34.,194.),vec2(23.,5.8));
    float bag = oval(p, vec2(37.,201.),vec2(22.,8.));
    float cheek = oval(p,vec2(48.,223.),vec2(34.,23.));
    float lips = oval(p,vec2(0.,262.),vec2(23.,10.));
    float under_lip = oval(p,vec2(0.,274.),vec2(16.,4.));
    float nose = oval(p,vec2(0.,225.),vec2(18.,12.));
    float nape = 1.-smoothstep(79.,119.,p.x);
    float jaw = 1.-smoothstep(290.,326.-min(29.,p.x*.32),p.y);
    float stubble = smoothstep(245.-.57*p.x,275.-.73*p.x,p.y)*nape*jaw;
    float moustache = oval(p,vec2(10.,251.+.24*p.x),vec2(19.,10.));
    float beard = max(moustache,stubble)*(1.-smoothstep(.0,.4,lips));
    float pore = patina(uv*.0043+variation,vec2(.5)).g-.622;
    float dust = patina(uv*.009+variation,vec2(.5,0.)).g-.236;
    vec3 noise = fract(vec3(floor(uv*1.76).xyx)*.1031);
    noise += dot(noise,noise.yzx+33.33);
    float grain = fract((noise.x+noise.y)*noise.z);
    float close = 1.-smoothstep(.7,1.84,fwidth(uv.y));
    float freckles = smoothstep(.029,.122,dust)*cheek;
    float fleck = clamp(.78+pore*1.09+dust*.55+(grain-.5)*.53*close,.32,1.27);
    vec3 skin_tone = base * (1. + pore*.39 + dust*.10 - freckles*.064);
    skin_tone *= 1.+.057*close*(grain-.5);
    skin_tone *= vec3(1.,.974,.953) + vec3(.033,-.059,-.049)*(nose+cheek);
    skin_tone *= 1. - (.118+.105*maturity)*temple - (.07+.095*maturity)*bag - .153*under_lip;
    skin_tone *= 1. - (makeup ? .47 : .21)*lid;
    if (spectacles) skin_tone *= 1. - .088*oval(p,vec2(34.,211.),vec2(29.,10.));
    if (brim) skin_tone *= .69+.31*smoothstep(160.,209.,p.y);
    if (makeup) {
        vec3 lipstick = vec3(.64,.15,.125)*(.61+base.r*.48+pore);
        skin_tone = mix(skin_tone,lipstick,.58*smoothstep(.13,.64,lips));
    } else {
        float blue = min(.79,whiskers*beard*fleck*1.087);
        skin_tone = mix(skin_tone,vec3(.084,.065,.060),blue);
    }
    // Pliegues cortos, anclados a las UV para que sigan la expresión.
    float age = maturity * close;
    float ridge = p.y + .08*abs(p.x-22.) + .6*sin(.27*uv.x+variation) + pore*1.97;
    float lines = oval(p,vec2(0.,156.),vec2(46.,17.));
    float fold = cos(ridge*.91) + .33*cos(ridge*1.82);
    float smile = p.x - 13.6 - .524*(p.y-229.) + .0056*(p.y-229.)*(p.y-229.) + .5*grain;
    float cheeks = oval(p,vec2(20.,243.),vec2(17.,29.));
    float trough = 1.-smoothstep(.0,3.,abs(smile));
    float crescent = p.y-199.1 + .014*(p.x-35.)*(p.x-35.) + dust*2.;
    float wrinkle = 1.-smoothstep(.13,1.41,abs(crescent));
    skin_tone *= 1.-(.049*fold*lines+.211*trough*cheeks+.21*wrinkle*bag)*age;
    skin_tone *= 1.-.057*age*oval(p,vec2(0.,172.),vec2(12.,21.));
    float tzone = nose + oval(p,vec2(0.,164.),vec2(41.,21.));
    // Visibilidad difusa de la piel en reposo, interpolada por la animación.
    float cavity = 1. - texture(occlusion_map,UV).r;
    skin_tone *= 1. - cavity*vec3(.584,.696,.719);
    float relief = .031*pore+.014*dust+.0045*(grain-.5);
    NORMAL = normalize(NORMAL + vec3(dFdx(relief),dFdy(relief),.0)*3.6*close);
    ALBEDO = skin_tone;
    ROUGHNESS = clamp(.63-.18*tzone-.24*lips + .54*pore,.28,.82);
    SPECULAR = .32;
    // Luz difusa cálida transmitida en el contorno de la piel.
    EMISSION = skin_tone*vec3(.139,.099,.085)*(.78+.22*(1.-abs(dot(NORMAL,VIEW))));
    EMISSION += skin_tone*vec3(.196,.166,.13)*smoothstep(1.48,2.81,length(VERTEX))*max(0.,dot(NORMAL,VIEW));
}

// El mapa de sombras del cuarto no distingue los pliegues de la nariz.
// Luz envolvente en la piel, con más difusión en el canal rojo.
void light() {
    vec3 wrap = vec3(.37,.26,.23);
    vec3 ndl = (dot(NORMAL,LIGHT)+wrap)/(1.+wrap);
    vec3 diffuse = .5*(ndl+sqrt(ndl*ndl+.024));
    vec3 energy = LIGHT_COLOR/PI;
    if (LIGHT_IS_DIRECTIONAL) energy /= 1.+2.46*energy;
    vec3 halfway = normalize(LIGHT+VIEW);
    float spec = pow(max(.0,dot(NORMAL,halfway)),mix(93.,21.,ROUGHNESS));
    DIFFUSE_LIGHT += diffuse*energy*ATTENUATION;
    SPECULAR_LIGHT += .119*spec*energy*ATTENUATION;
}
