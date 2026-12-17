#version 330
in vec3 P,N,coord,axis;
flat in vec3 tint;
flat in int finish,link;
uniform sampler2D wood,grain,scuffs,stone,felt;
uniform sampler2DShadow lightDepth;
uniform vec3 eye, sun, lightColor;
uniform vec2 offset;
uniform float exposure;
uniform int stock;

out vec4 pixel;
const int PLASTIC=0, ALLOY=1, CAP=2, SEAL=3, WOOD=4, MAT=5, FLOOR=6,
          PAINT=7, BRIGHT=8, TAPE=9, EXTRUSION=10, PAD=11;
float sat(float a){return clamp(a,0.,1.);}
float sq(float a){return a*a;}
float line(float a, float w, float blur){return 1.-smoothstep(w-blur,w+blur,abs(a));}
float strip(float x,float interval,float w,float blur){
    return line((fract(x/interval+.5)-.5)*interval,w,blur);
}
float boxDistance(vec2 p, vec2 b){
    vec2 q=abs(p)-b;
    return length(max(q,0.))+min(max(q.x,q.y),0.);
}
float shade(vec3 p,vec3 n){
    vec2 luv=((p.xy-sun.xy/sun.z*p.z-vec2(.06,.2))/.86)*.5+.5;
    float bias=mix(.0038,.0008,sat(dot(n,sun)));
    vec3 uv=vec3(luv,.9-p.z-bias);
    float lit=texture(lightDepth,uv);
    float size=mix(.0025,.0065,smoothstep(.04,.45,length(p.xy)));
    if(p.z>.003) size=.0019;
    // Finite light source. Use native bilinear PCF inside each sample.
    const vec2 ring[8]=vec2[8](vec2(.3,.4),vec2(-.4,.3),vec2(-.3,-.4),vec2(.4,-.3),
        vec2(.19,.98),vec2(-.98,.19),vec2(-.19,-.98),vec2(.98,-.19));
    for(int i=0;i<8;++i) lit+=texture(lightDepth,uv+vec3(size*ring[i],0.));
    return lit/9.;
}
// Approximate a large overhead strip, a window to the left and dark equipment
// beyond the worktop. The lobe broadens for rougher materials.
vec3 studio(vec3 r,float roughness){
    float blur=.03+roughness*roughness*1.55;
    vec3 env=mix(vec3(.171,.155,.14),vec3(.52,.56,.61),
                 smoothstep(-.08-blur,.18+blur,r.z));
    float panel=line(r.x+.42,.21,blur)*line(r.y-.04,.56,blur)*sat(r.z*3.);
    float window=line(r.z-.35,.32,blur)*line(r.y-.25,.56,blur)*sat(-r.x*3.);
    float fill=line(r.z-.43,.095,blur)*line(r.x-.65,.23,blur);
    float bounce=line(r.z+.38,.13,blur)*line(r.x-.2,.6,blur);
    float striplight=line(r.x+.32,.155,blur)*smoothstep(.3,.59,-r.z);
    env+=vec3(1.15,1.19,1.22)*striplight+.24*smoothstep(.1,.57,-r.z);
    return env+vec3(1.95,1.91,1.88)*panel+vec3(.94,1.,1.07)*window+
           vec3(1.3,1.44,1.7)*fill+vec3(.29,.24,.16)*bounce;
}
void main(){
    vec3 n=normalize(N);
    vec3 v=normalize(eye-P);
    vec3 c=tint;
    float rough=.49, metal=.12, ao=1., emission=0.;
    vec2 uv=coord.xy;
    float d=.0;
    if (finish==FLOOR) {
        vec2 f=uv+vec2(.23,.09);
        vec3 mixstone=texture(stone,uv*.87+offset).rgb;
        float fine=texture(stone,uv*3.9-offset*.5).r;
        float scrape=texture(scuffs,f*1.41).g;
        c=vec3(.375,.388,.40)+.61*(mixstone-.65)+.22*(fine-.65)+.16*(scrape-.58);
        vec2 seam=abs(fract(f/.88)-.5)*.88;
        float s=min(seam.x,seam.y);
        c*=.64+.36*smoothstep(.0005,.005,s);
        c+=.035*line(s-.005,.001,.002);
        // Worn paint on the perimeter of the robot station.
        float guide=line(abs(uv.x)-.789,.026,.0015);
        c=mix(c,vec3(.86,.61,.18)*(.7+.36*scrape),guide*smoothstep(.33,.65,scrape));
        float edge=boxDistance(uv-vec2(.0,.12),vec2(.495,.43));
        ao*=.36+.64*smoothstep(-.04,.37,edge);
        ao*=.76+.24*smoothstep(.04,.5,boxDistance(uv-vec2(.09,.19),vec2(.55,.46)));
        ao*=.67+.33*smoothstep(.01,.72,edge);
        rough=.93; metal=0.;
    } else if (finish==WOOD) {
        vec2 grainUV=vec2(coord.y,coord.x)*.99+vec2(.384,.5)+offset*.15;
        vec3 w=texture(wood,grainUV).rgb;
        float gr=texture(grain,uv*vec2(.82,.53)).r;
        float scratches=texture(scuffs,uv*1.55).r;
        c=w*vec3(1.03,.971,.885)+(gr-.78)*.27+(scratches-.57)*.1;
        if(abs(axis.y)>.65){
            float layers=strip(P.z,.0037,.00065,.00095);
            c*=.89-.17*layers;
        }
        float matEdge=boxDistance(uv-vec2(0.,-.02),vec2(.414,.255));
        float plate=boxDistance(uv-vec2(0.,.455),vec2(.106,.102));
        float rail=abs(abs(uv.x)-.48)-.013;
        ao*=.65+.35*smoothstep(0.,.012,min(matEdge,min(plate,rail)));
        ao*=.59+.41*smoothstep(0.,.065,plate);
        rough=.58+(scratches-.57)*.29;
        metal=0.;
        if(stock==1) {
            c*=vec3(.69,.57,.46);
            c+=.32*(w-.71);
        } else if(stock==2) {
            c=vec3(.54,.58,.64)+.48*(gr-.78)+.18*(scratches-.57);
            rough=.47+.35*(gr-.78); metal=.67;
        }
    } else if (finish==MAT) {
        // Low-contrast printed grid on a pebbled anti-static work mat.
        float fibre=texture(felt,uv*2.15+offset).g;
        float dust=texture(scuffs,vec2(1.12,1.25)*uv+offset).g;
        float wax=texture(stone,uv*.87+offset).g;
        if(stock==2) c*=vec3(1.,1.07,1.20);
        if(stock==1) c*=vec3(.86,.99,.91);
        c+=.24*(fibre-.5)+.19*(dust-.57)+.16*(wax-.64);
        float fade=.59+.4*smoothstep(.28,.7,dust);
        float grid=max(strip(uv.x,.05,.0005,.00082),strip(uv.y,.05,.0005,.00082));
        float major=max(strip(uv.x,.1,.00055,.001),strip(uv.y,.1,.00055,.001));
        float frame=boxDistance(uv-vec2(0.,-.02),vec2(.397,.238));
        float ticks=strip(uv.x,.01,.00054,.0009);
        float along=abs(uv.y+.02)-.238;
        float length=mix(.005,.011,strip(uv.x,.05,.001,.0009));
        float rule=ticks*step(.0,along)*step(along,length);
        c+=fade*((.068*grid+.067*major)*step(frame,0.)+.35*line(frame,.0007,.001)+.42*rule);
        float notch=strip(uv.x,.1,.0011,.0009)*strip(uv.y,.1,.005,.001)
                   +strip(uv.y,.1,.0011,.0009)*strip(uv.x,.1,.005,.001);
        c+=.22*notch*fade*step(frame,0.);
        rough=.8+(fibre-.5)*.4;metal=0.;
    } else if (finish==TAPE) {
        float wear=texture(scuffs,uv*4.).r;
        float d=boxDistance(uv,vec2(.074,.034));
        float ink=max(line(d,.0027,.00095),line(uv.y,.0012,.0007)*step(abs(uv.x),.058));
        c=mix(c,vec3(.29,.99,.76),ink)*(.86+.22*wear);
        rough=.7; metal=.03; emission=.13*ink;
    } else {
        // Body-space shading avoids texture swimming as the robot moves.
        vec3 a=abs(axis);
        vec2 plane=a.z>.68?coord.xy:(a.x>a.y?coord.yz:coord.xz);
        float brushed=texture(grain,plane*vec2(3.,1.12)).r;
        float abrasion=texture(scuffs,plane*4.08+offset*.6).r;
        d=abrasion-.57;
        if (finish==ALLOY || finish==EXTRUSION) {
            if(link==3 || link==4) {
                c*=1.065;
                float phi=atan(coord.y,coord.x);
                brushed=texture(grain,vec2(phi*.32,coord.z*1.4)).r;
                float band=link==3?line(coord.z-.212,.104,.028):line(coord.z-.206,.094,.022);
                ao*=.71+.29*band;
            }
            if(finish==EXTRUSION){
                brushed=texture(grain,coord.yx*1.2).r;
                c*=1.-.79*line(abs(P.x)-.48,.002,.001);
            }
            metal=.77;
            c*=1.+.44*(brushed-.78)+d*.12;
            rough=clamp(.305+.48*(brushed-.78)+d*.17,.2,.56);
        } else if (finish==PLASTIC || finish==CAP) {
            c*=1.+d*.18;
            rough=(finish==CAP?.33:.51)+d*.18;metal=finish==CAP?.025:.19;
        } else if (finish==SEAL || finish==PAD) {
            c*=1.+.3*d;
            if(finish==PAD) c+=.09*strip(coord.z,.003,.00056,.00061);
            rough=.82;metal=0.;
        } else if(finish==PAINT) {
            vec3 margins=vec3(.06,.021,.025)-abs(coord);
            float bevel=min(max(margins.x,margins.y),min(max(margins.y,margins.z),max(margins.x,margins.z)));
            float wear=(1.-smoothstep(.0,.0038,bevel))*smoothstep(.49,.72,abrasion);
            c=mix(c,vec3(.92,.72,.49),.8*wear);
            c*=1.+.19*d;
            rough=.39+d*.29;metal=.28;
        } else if(finish==BRIGHT){
            emission=.67;
        }
        if(link>0){
            ao*=.56+.44*smoothstep(-.009,.045,P.z);
        }
    }
    vec3 linear=max(c,0.)*max(c,0.);
    float diffuse=sat(dot(n,sun));
    float lit=1.;
    #ifndef FAST
    if(link>0 && finish!=TAPE && diffuse>0.) lit=shade(P,n);
    #endif
    float nv=max(.002,dot(n,v));
    vec3 r=reflect(-v,n);
    vec3 h=normalize(v+sun);
    float nh=sat(dot(n,h));
    float a2=sq(sq(rough))+0.012;
    float distribution=a2/sq((nh*nh)*(a2-1.)+1.);
    float k=.125*sq(rough+1.);
    float geom=.25/max(.01,(nv*(1.-k)+k)*(diffuse*(1.-k)+k));
    vec3 f0=mix(vec3(.038),linear,metal);
    vec3 fresnel=f0+(1.-f0)*pow(1.-sat(dot(v,h)),5.);
    vec3 spec=distribution*geom*fresnel;
    vec3 ibl=f0+(max(vec3(1.-rough),f0)-f0)*pow(1.-nv,5.);
    vec3 hemi=mix(vec3(.24,.19,.157),vec3(.475,.526,.608),n.z*.5+.5);
    vec3 env=studio(r,rough)*ibl*(1.-.59*rough);
    float rim=sat(dot(n,normalize(vec3(.61,.91,.46))));
    vec3 bounce=hemi+.25*rim*vec3(.95,.98,1.);
    vec3 outgoing=((1.-metal)*linear*bounce+env)*ao;
    outgoing+=((1.-metal)*linear+spec)*diffuse*lit*lightColor*sqrt(ao);
    outgoing+=linear*emission;
    vec3 light=outgoing*exposure;
    light=mix(light,.66+.34*(1.-exp(-max(light-.66,0.)/.34)),step(.66,light));
    pixel=vec4(sqrt(max(vec3(0.),light)),1.);
}
