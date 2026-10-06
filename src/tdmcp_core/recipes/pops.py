"""POPs (TD 2025): a grid surface bent by 4D noise inside a Geometry COMP, rendered with a camera and a light."""

NAME = "pops"
SUMMARY = "POP surface: grid POP -> noise POP (4D, animated) in a Geometry COMP -> Render TOP"
OPTIONS = {
    "detail": (160, "grid rows and columns", None),
    "height": (0.5, "noise amplitude", None),
}
OUTPUT = "out"


def NOTES(o):
    return ["the POPs live inside geo; the node with display and render flags on is what gets drawn",
            "knobs: geo/warp.amp0 (height), geo/warp.period, geo/warp.t4d speed, geo.rx (tilt)"]


def render_rig(o, extra_geo_pars=None):
    """Geometry COMP + material + camera + light + render, shared with the instancing recipe."""
    geo_pars = {"material": "$mat", "rx": -55}
    geo_pars.update(extra_geo_pars or {})
    return [
        {"id": "geo", "type": "geometryCOMP", "pars": geo_pars},
        {"id": "mat", "type": "phongMAT"},
        {"id": "cam", "type": "cameraCOMP", "pars": {"tz": 6}},
        {"id": "light", "type": "lightCOMP", "pars": {"tx": 3, "ty": 4, "tz": 6}},
        {"id": "render", "type": "renderTOP", "pars": {
            "camera": "$cam", "geometry": "$geo", "lights": "$light", "resolution": [o["w"], o["h"]],
            "antialias": "aa4", "bgcolora": 1}},  # opaque black; the default background is transparent
        {"id": "out", "type": "nullTOP"},
    ]


def steps(o):
    n = int(o["detail"])
    return [
        {"nodes": render_rig(o), "connections": [["render", "out"]]},
        {"parent": "geo", "clear": True,
         "nodes": [
             {"id": "grid", "type": "gridPOP", "pars": {
                 "surftype": "triangles", "sizex": 5, "sizey": 5, "cols": n, "rows": n}},
             {"id": "warp", "type": "noisePOP", "pars": {
                 "type": "simplex4d", "noisesize": "1", "combineop": "translatealongnormal", "period": 2.5,
                 "amp0": o["height"], "computenormals": True, "t4d": {"expr": "absTime.seconds*0.25"}}},
             {"id": "surface", "type": "nullPOP", "flags": {"display": True, "render": True}},
         ],
         "connections": [["grid", "warp"], ["warp", "surface"]]},
    ]
