#version 330
in vec2 uv;
uniform sampler2D backdrop, depth;
uniform mat4 unproject;
uniform sampler2DShadow lightDepth;
uniform vec3 sun;
uniform mat4 blockInv;
uniform vec3 tcp;
out vec4 pixel;
float distBox(vec2 p,vec2 b) {
    return length(max(abs(p)-b,0.));
}
void main(){
    float z=texture(depth,uv).r;
    gl_FragDepth=z;
    vec4 h=unproject*vec4(vec3(uv,z)*2.-1.,1.);
    vec3 p=h.xyz/h.w;
    vec3 col=texture(backdrop,uv).rgb;
    if (p.z>-.008){
        vec2 luv=((p.xy-sun.xy/sun.z*p.z-vec2(.06,.2))/.86)*.5+.5;
        vec3 coord=vec3(luv,.899-p.z);
        float lit=texture(lightDepth,coord);
        #ifdef FAST
            const float radius=.0021;
            const int count=4;
        #else
            const float radius=.0045;
            const int count=12;
        #endif
        const vec2 ring[12]=vec2[12](vec2(.3,.4),vec2(-.4,.3),vec2(-.3,-.4),vec2(.4,-.3),
           vec2(.19,.98),vec2(-.98,.19),vec2(-.19,-.98),vec2(.98,-.19),
           vec2(-.51,.81),vec2(.51,-.81),vec2(.81,.51),vec2(-.81,-.51));
        for(int i=0;i<count;++i) lit+=texture(lightDepth,coord+vec3(radius*ring[i],0.));
        lit/=float(count+1);
        vec3 local=(blockInv*vec4(p,1.)).xyz;
        float dist=distBox(local.xy,vec2(.059,.021));
        float clearance=max(0.,abs(local.z)-.025);
        float ambient = 1.-.50*exp(-dist*125.-clearance*56.);
        ambient*=1.-.27*exp(-dist*32.-clearance*11.);
        ambient*=1.-.28*exp(-length(p.xy-tcp.xy)*15.-tcp.z*6.);
        ambient*=.53+.47*smoothstep(.065,.117,length(p.xy-vec2(0.,.455)));
        col*=mix(vec3(.60,.655,.714),vec3(1.),lit)*ambient;
    }
    pixel=vec4(col,1.);
}
