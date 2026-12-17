#version 330
// Small, depth-limited contact darkening. Opposing rays cancel the tilt of
// uninterrupted surfaces, so the work mat and its printed grid stay evenly lit.
uniform sampler2D rgbFrame, zFrame;
in vec2 uv;
out vec4 pixel;
float readZ(vec2 t) {
    return texture(zFrame,t).r;
}
float darken(vec2 t,float z,vec2 stepUV) {
    float p=(z-readZ(t+stepUV))*1450.;
    float q=(z-readZ(t-stepUV))*1450.;
    float contrast=smoothstep(.055,.49,p+q);
    return contrast*(1.-smoothstep(1.4,2.4,max(abs(p),abs(q))));
}
float luma(vec3 c){return dot(c,vec3(.25,.6,.15));}
void main() {
    vec2 ds=1./vec2(textureSize(rgbFrame,0));
    vec3 c=texture(rgbFrame,uv).rgb;
    vec3 a=texture(rgbFrame,uv+vec2(ds.x,0.)).rgb;
    vec3 b=texture(rgbFrame,uv-vec2(ds.x,0.)).rgb;
    vec3 d=texture(rgbFrame,uv+vec2(0.,ds.y)).rgb;
    vec3 e=texture(rgbFrame,uv-vec2(0.,ds.y)).rgb;
    vec3 avg=.25*(a+b+d+e);
    float edge=smoothstep(.06,.24,abs(luma(avg)-luma(c)));
    c=mix(c,avg,.07+.45*edge);
    float z=readZ(uv);
    float ao=darken(uv,z,ds*vec2(3.,0.))+darken(uv,z,ds*vec2(0.,3.))+
             darken(uv,z,ds*vec2(4.,4.))+darken(uv,z,ds*vec2(-4.,4.))+
             darken(uv,z,ds*vec2(10.,3.))+darken(uv,z,ds*vec2(-3.,10.));
    c*=1.-.067*ao;
    float grain=fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.0671,.00584))))-.5;
    vec2 pos=uv-vec2(.5,.48);
    c*=1.03-dot(pos,pos)*.38;
    pixel=vec4(c+.012*grain,1.);
}
