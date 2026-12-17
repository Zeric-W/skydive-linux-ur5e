#version 330
in vec3 pos, normal, color;
in float material, body;
uniform mat4 links[16];
uniform mat4 camera;
out vec3 P,N,coord,axis;
flat out vec3 tint;
flat out int finish,link;
void main(){
    link=int(body);
    mat4 model=links[link];
    P=(model*vec4(pos,1.)).xyz;
    N=mat3(model)*normal;
    coord=pos;
    axis=normal;
    tint=color;
    finish=int(material);
    gl_Position=camera*vec4(P,1.);
}
