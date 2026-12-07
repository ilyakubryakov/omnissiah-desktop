#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 low;
    vec4 high;
};
layout(binding = 1) uniform sampler2D source;

vec3 toLinear(vec3 c) {
    return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(vec3(0.04045), c));
}
vec3 toSrgb(vec3 c) {
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}

void main() {
    vec4 texel = texture(source, qt_TexCoord0);
    vec3 straight = texel.a > 0.0 ? texel.rgb / texel.a : vec3(0.0);
    float luma = dot(straight, vec3(0.2126, 0.7152, 0.0722));
    vec3 tinted = toSrgb(mix(toLinear(low.rgb), toLinear(high.rgb), luma));
    fragColor = vec4(tinted * texel.a, texel.a) * qt_Opacity;
}
