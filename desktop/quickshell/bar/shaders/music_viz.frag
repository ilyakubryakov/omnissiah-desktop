#version 440
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    mat4 l0;
    mat4 l1;
    mat4 l2;
    mat4 l3;
    mat4 l4;
    mat4 l5;
    vec4 cell;
    vec4 area;
    vec4 playedColor;
    vec4 restColor;
    vec4 glowColor;
    float played;
    float glow;
};
float lit(int column) {
    if (column < 0 || column >= int(cell.x)) return 0.0;
    int slot = column / 16, at = column - slot * 16;
    int r = at / 4, c = at - r * 4;
    if (slot == 0) return l0[c][r];
    if (slot == 1) return l1[c][r];
    if (slot == 2) return l2[c][r];
    if (slot == 3) return l3[c][r];
    if (slot == 4) return l4[c][r];
    return l5[c][r];
}

void main() {
    float pitch = cell.z;
    vec2 p = qt_TexCoord0 * area.xy - vec2(area.z);
    float mid = cell.y * pitch;
    int column = int(floor(p.x / pitch));
    float rows = lit(column);
    float dotAlpha = 0.0;
    if (rows > 0.0 && abs(p.y - mid) < rows * pitch) {
        float corner = cell.w * 0.3;
        vec2 d = abs(fract(p / pitch) - 0.5) * pitch - (cell.w * 0.5 - corner);
        float distance = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - corner;
        dotAlpha = clamp(0.5 - distance * area.w, 0.0, 1.0);
    }
    float t = played < 0.0 ? 1.0 : clamp(played - float(column), 0.0, 1.0);
    vec4 ink = mix(restColor, playedColor, t) * dotAlpha;
    float halo = 0.0;
    if (glow > 0.0) {
        float nearest = 1.0e6;
        int reach = int(ceil(area.z / pitch));
        for (int i = -6; i <= 6; i++) {
            if (i < -reach || i > reach) continue;
            float lights = lit(column + i);
            if (lights <= 0.0) continue;
            vec2 d = abs(p - vec2((float(column + i) + 0.5) * pitch, mid)) - vec2(pitch * 0.5, lights * pitch);
            nearest = min(nearest, length(max(d, 0.0)));
        }
        float sigma = area.z * 0.4;
        halo = glow * 0.5 * exp(-nearest * nearest / (2.0 * sigma * sigma));
    }
    fragColor = (ink + glowColor * halo * (1.0 - ink.a)) * qt_Opacity;
}
