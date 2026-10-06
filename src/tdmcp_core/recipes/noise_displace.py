"""An image pushed around by an animated noise through a Displace TOP."""

NAME = "noise_displace"
SUMMARY = "image warped by animated noise: movie file in + noise -> displace"
OPTIONS = {
    "file": ("", "image or movie to warp; empty = TD's TestPattern.jpg sample", None),
    "strength": (0.04, "displace weight in X and Y", None),
}
OUTPUT = "out"


def NOTES(o):
    return ["knobs: warp.displaceweightx/y (strength), map.period (size of the waves), map.tz speed",
            "replace src.file with your own image or movie"]


def steps(o):
    file_spec = o["file"] or {"expr": "app.samplesFolder + '/Map/TestPattern.jpg'"}
    return [{
        "nodes": [
            {"id": "src", "type": "moviefileinTOP", "pars": {
                "file": file_spec, "outputresolution": "custom", "resolution": [o["w"], o["h"]]}},
            {"id": "map", "type": "noiseTOP", "pars": {
                "type": "simplex3d", "period": 1.6, "harmon": 1, "mono": False, "resolution": [o["w"], o["h"]],
                "tz": {"expr": "absTime.seconds*0.2"}}},
            {"id": "warp", "type": "displaceTOP", "pars": {
                "displaceweightx": o["strength"], "displaceweighty": o["strength"]}},
            {"id": "out", "type": "nullTOP"},
        ],
        "connections": [["src", "warp"], ["map", "warp"], ["warp", "out"]],
    }]
