// Cuatro materiales con margen en el atlas. El reflejo de las coordenadas
// evita cortes y conserva la derivada para filtrar texturas a distancia.
uniform sampler2D surfaces : source_color, filter_linear_mipmap_anisotropic;

vec3 patina(vec2 uv, vec2 tile) {
    vec2 inside = abs(fract(uv*.5)*2.-1.);
    return texture(surfaces, tile + .014 + .472*inside).rgb;
}

float tweed(vec2 uv) {
    vec3 threads = patina(uv,vec2(0.,.5));
    return clamp(.26+threads.g*1.84,.48,1.91);
}
