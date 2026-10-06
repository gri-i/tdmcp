"""A GLSL TOP that draws on its own, animated by a uTime uniform fed from absTime.seconds."""

NAME = "glsl_time"
SUMMARY = "GLSL plasma: a pixel shader with a uTime uniform (Vectors page) driven by absTime.seconds"
OPTIONS = {
    "speed": (0.4, "multiplier on uTime inside the shader", None),
}
OUTPUT = "out"

SHADER = """// tdmcp recipe glsl_time: plasma animated by uTime (GLSL TOP, Vectors page: vec0name = uTime)
uniform float uTime;
out vec4 fragColor;

void main()
{
    vec2 uv = vUV.st * 2.0 - 1.0;
    uv.x *= uTDOutputInfo.res.z / uTDOutputInfo.res.w;   // keep circles round: res = (1/w, 1/h, w, h)
    float t = uTime * SPEED;
    float v = sin(uv.x * 3.0 + t)
            + sin(uv.y * 4.0 - t * 1.3)
            + sin((uv.x + uv.y) * 2.5 + t * 0.7)
            + sin(length(uv) * 6.0 - t * 2.0);
    vec3 color = 0.5 + 0.5 * cos(v * 1.2 + vec3(0.0, 2.1, 4.2));
    fragColor = TDOutputSwizzle(vec4(color, 1.0));
}
"""


def NOTES(o):
    return ["edit the shader with set_dat_text on shader_pixel; compile errors come back at once",
            "more uniforms: Vectors page vec1name/vec1valuex..., same as uTime"]


def steps(o):
    return [{
        "nodes": [
            {"id": "shader", "type": "glslTOP", "pars": {
                "outputresolution": "custom", "resolution": [o["w"], o["h"]], "format": "rgba16float",
                "vec0name": "uTime", "vec0valuex": {"expr": "absTime.seconds"}},
             "code": {"pixeldat": SHADER.replace("SPEED", repr(float(o["speed"])))}},
            {"id": "out", "type": "nullTOP"},
        ],
        "connections": [["shader", "out"]],
    }]
