#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float closure;
    float eyeLight;
};
layout(binding = 1) uniform sampler2D closedEye;

void main() {
    vec2 uv = qt_TexCoord0;
    // Only a feathered oval around each eye. No full-face distortion or blur.
    vec2 p = (uv - vec2(0.5, 0.5)) * 2.0;
    float boundary = 1.0 - smoothstep(0.78, 1.0, length(p));
    // Upper lid advances downwards, with a slightly curved, soft boundary.
    float front = mix(-0.16, 1.2, closure) - 0.11 * p.x * p.x;
    float cover = (1.0 - smoothstep(front - 0.08, front + 0.08, uv.y))
                  * boundary * smoothstep(0.0, 0.08, closure);
    vec4 lid = texture(closedEye, uv) * cover;
    // Low-amplitude cyan reflection confined to the original iris region.
    vec2 iris = (uv - vec2(0.54, 0.47)) / vec2(0.15, 0.21);
    float light = max(0.0, 1.0 - dot(iris, iris)) * eyeLight * (1.0 - closure);
    vec4 glint = vec4(vec3(0.18, 0.76, 1.0) * light, light);
    fragColor = (lid + glint * (1.0 - lid.a)) * qt_Opacity;
}
