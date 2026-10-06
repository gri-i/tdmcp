"""Feedback loop: a slowly moving noise smeared into trails by a feedback TOP that drifts and fades."""

NAME = "feedback"
SUMMARY = "feedback trails: noise -> feedback (zoom + rotate + fade) -> composite"
OPTIONS = {
    "zoom": (1.01, "scale per frame inside the loop; above 1 trails fly outward", None),
    "rotate": (0.6, "degrees per frame inside the loop", None),
    "decay": (0.95, "how much of the last frame survives (0..1); higher = longer trails", None),
}
OUTPUT = "out"


def NOTES(o):
    return ["knobs: drift.sx/sy (zoom), drift.rotate, fade.brightness1 (decay), shape.inlow/inhigh (how sparse), "
            "seed.period and seed.tz speed",
            "a feedback loop only grows while something shows it every frame (a viewer, a window, an output)"]


def steps(o):
    return [{
        "nodes": [
            {"id": "seed", "type": "noiseTOP", "pars": {
                "type": "simplex3d", "period": 0.9, "harmon": 1, "mono": False, "resolution": [o["w"], o["h"]],
                "tz": {"expr": "absTime.seconds*0.25"}}},
            # keep only the peaks of the noise: sparse blobs on black, so the trails stay visible
            {"id": "shape", "type": "levelTOP", "pars": {"inlow": 0.62, "inhigh": 0.72}},
            {"id": "fb", "type": "feedbackTOP", "pars": {"top": "$out"}},
            {"id": "drift", "type": "transformTOP", "pars": {
                "sx": o["zoom"], "sy": o["zoom"], "rotate": o["rotate"], "extend": "zero"}},
            # brightness, not opacity: opacity only lowers alpha, the colour stays and the frame fills up
            {"id": "fade", "type": "levelTOP", "pars": {"brightness1": o["decay"]}},
            {"id": "mix", "type": "compositeTOP", "pars": {"operand": "brightest"}},
            {"id": "out", "type": "nullTOP"},
        ],
        "connections": [["seed", "shape"], ["shape", "fb"], ["fb", "drift"], ["drift", "fade"],
                        ["shape", "mix"], ["fade", "mix"], ["mix", "out"]],
    }]
