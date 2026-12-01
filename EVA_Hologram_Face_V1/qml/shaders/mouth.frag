#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float wMbp;
    float wMedium;
    float wA;
    float wEi;
    float wOu;
    float amount;
};
layout(binding=1) uniform sampler2D mbp;
layout(binding=2) uniform sampler2D medium;
layout(binding=3) uniform sampler2D vowelA;
layout(binding=4) uniform sampler2D ei;
layout(binding=5) uniform sampler2D ou;
void main() {
    vec2 uv=qt_TexCoord0;
    vec2 p=(uv-vec2(.5,.5))*2.;
    float mask=1.-smoothstep(.76,1.,length(p));
    vec4 color=texture(mbp,uv)*wMbp+texture(medium,uv)*wMedium+
               texture(vowelA,uv)*wA+texture(ei,uv)*wEi+texture(ou,uv)*wOu;
    float total=wMbp+wMedium+wA+wEi+wOu;
    color/=max(1.,total);
    fragColor=color*mask*amount*qt_Opacity;
}
