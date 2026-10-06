"""GPU instancing: a noise TOP's pixels become positions of many small boxes."""

from .pops import render_rig

NAME = "instancing"
SUMMARY = "instancing: noise TOP (32-bit, r/g/b = x/y/z) drives box POP instances in a Geometry COMP"
OPTIONS = {
    "count": (32, "instances per side: count x count boxes", None),
    "spread": (2.5, "noise amplitude = how far boxes fly from the centre", None),
}
OUTPUT = "out"


def NOTES(o):
    return ["each pixel of pos is one instance: r, g, b -> tx, ty, tz (geo, Instance page)",
            "knobs: pos.amp (spread), pos.period, pos.tz speed, geo/box size"]


def steps(o):
    n = int(o["count"])
    geo = {"instancing": True, "instancecountmode": "oplength", "instanceop": "$pos",
           "instancetx": "r", "instancety": "g", "instancetz": "b", "rx": 0}
    nodes = [{"id": "pos", "type": "noiseTOP", "pars": {
        "resolution": [n, n], "format": "rgba32float", "mono": False, "offset": 0, "amp": o["spread"],
        "period": 1.2, "tz": {"expr": "absTime.seconds*0.15"}}}] + render_rig(o, geo)
    return [
        {"nodes": nodes, "connections": [["render", "out"]]},
        {"parent": "geo", "clear": True,
         "nodes": [{"id": "box", "type": "boxPOP", "pars": {"sizex": 0.06, "sizey": 0.06, "sizez": 0.06},
                    "flags": {"display": True, "render": True}}]},
    ]
