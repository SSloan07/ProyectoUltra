shader_type spatial;
render_mode unshaded, cull_disabled;
uniform bool green;
varying vec3 form;
void vertex(){
    form = VERTEX;
}

void fragment() {
    float edge = 1.-abs(dot(VIEW,NORMAL));
    float rim = edge*edge;
    float y = form.y+.5;
    float flutes = .5+.5*cos(atan(form.x,form.z)*32.);
    vec3 bounce = (INV_VIEW_MATRIX*vec4(reflect(-VIEW,NORMAL),0.)).xyz;
    vec2 panes = bounce.zy/max(.01,-bounce.x);
    vec2 window = 1.-smoothstep(vec2(.47,.20),vec2(.66,.37),abs(panes-vec2(0.,.31)));
    float reflection = window.x*window.y*smoothstep(.01,.47,-bounce.x)
        *smoothstep(.01,.16,abs(fract(panes.x*3.)-.5));
    vec3 glass;
    if (green) {
        vec3 lip = vec3(.075,.536,.286);
        vec3 jade = vec3(.009,.164,.093);
        glass = mix(lip,jade,smoothstep(.01,.87,y));
        glass += vec3(.02,.13,.057)*rim;
        glass += (1.-smoothstep(.0,.057,y))*vec3(.42,.27,.06);
        glass += reflection*vec3(.38,.50,.45);
        glass += .17*pow(max(0.,dot(bounce,normalize(vec3(.25,.96,-.28)))),95.);
    } else {
        float shadow = smoothstep(.19,.52,abs(form.y));
        glass = mix(vec3(1.,.81,.55),vec3(.52,.262,.084),
                    .57*shadow+.24*rim+.085*flutes);
        glass += reflection*.059;
    }
    ALBEDO = glass*COLOR.rgb;
}
