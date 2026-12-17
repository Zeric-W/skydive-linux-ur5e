#version 330
in vec3 pos;
in float body;
uniform mat4 links[16];
uniform vec2 slope;
void main(){
    vec3 p=(links[int(body)]*vec4(pos,1.)).xyz;
    gl_Position=vec4((p.xy-slope*p.z-vec2(.06,.2))/.86, .8-2.*p.z, 1.);
}
