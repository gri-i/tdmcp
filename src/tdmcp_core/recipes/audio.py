"""Audio-reactive: any TD audio source -> loudness and spectrum -> parameters of a visual."""

NAME = "audio"
SUMMARY = "audio-reactive: audio source -> loudness (analyze, smoothed) drives a noise; spectrum as a texture"
SOURCES = {
    # source: (nodes that produce audio, id of the audio CHOP)
    "device": "Audio Device In: microphone or line input (Device page picks it)",
    "file": "Audio File In: a sound file; default TD's SonarBlackie666.wav sample",
    "stream": "Audio Stream In: a network stream (url option)",
    "ndi": "NDI In TOP + Audio NDI CHOP: sound of an NDI source (set ndi_in's source)",
    "movie": "Movie File In TOP + Audio Movie CHOP: sound track of a movie file",
    "oscillator": "Audio Oscillator CHOP: a test tone, no hardware needed",
}
OPTIONS = {
    "source": ("device", "where the sound comes from", tuple(SOURCES)),
    "file": ("", "sound or movie file for source file/movie; empty = a TD sample", None),
    "url": ("", "stream URL for source stream", None),
    "gain": (6.0, "loudness multiplier before the 0..1 clamp; raise it for a quiet microphone", None),
}
OUTPUT = "out"


def NOTES(o):
    notes = ["source: " + SOURCES[o["source"]],
             "drive (CHOP, one channel 0..1) is the smoothed loudness: use op('drive')[0] in any expression",
             "spectex is the spectrum as a texture (one row per channel) for shaders or displace"]
    if o["source"] == "stream" and not o["url"]:
        notes.append("set src.url to the stream address")
    if o["source"] == "ndi":
        notes.append("pick the NDI source in ndi_in (NDI In TOP, Source parameter)")
    if o["source"] == "device":
        notes.append("macOS asks once to allow TouchDesigner to use the microphone")
    return notes


def _source_nodes(o):
    kind = o["source"]
    if kind == "device":
        return [{"id": "src", "type": "audiodeviceinCHOP"}], []
    if kind == "file":
        file_spec = o["file"] or {"expr": "app.samplesFolder + '/Audio/SonarBlackie666.wav'"}
        return [{"id": "src", "type": "audiofileinCHOP", "pars": {"file": file_spec, "repeat": "on"}}], []
    if kind == "stream":
        return [{"id": "src", "type": "audiostreaminCHOP", "pars": {"url": o["url"]}}], []
    if kind == "ndi":
        return [{"id": "ndi_in", "type": "ndiinTOP"},
                {"id": "src", "type": "audiondiCHOP", "pars": {"ndiintop": "$ndi_in"}}], []
    if kind == "movie":
        file_spec = o["file"] or {"expr": "app.samplesFolder + '/Map/Count.mov'"}
        return [{"id": "movie", "type": "moviefileinTOP", "pars": {"file": file_spec}},
                {"id": "src", "type": "audiomovieCHOP", "pars": {"moviefileintop": "$movie"}}], []
    return [{"id": "src", "type": "audiooscillatorCHOP", "pars": {  # a tone that swells, to see the reaction
        "wavetype": "sin", "frequency": 220, "amp": {"expr": "0.25 + 0.25 * math.sin(absTime.seconds * 3)"}}}], []


def steps(o):
    nodes, wires = _source_nodes(o)
    # 0 until the source delivers channels (an NDI or stream source not chosen yet)
    drive = "(op('$drive')[0] if op('$drive').numChans else 0)"
    nodes += [
        {"id": "loud", "type": "analyzeCHOP", "pars": {"function": "rmspower"}},
        {"id": "mono", "type": "mathCHOP", "pars": {"chanop": "avg", "gain": o["gain"]}},
        {"id": "smooth", "type": "lagCHOP", "pars": {"lag1": 0.03, "lag2": 0.35}},
        {"id": "clamp", "type": "limitCHOP", "pars": {"type": "clamp", "min": 0, "max": 1}},
        {"id": "drive", "type": "nullCHOP"},
        {"id": "spectrum", "type": "audiospectrumCHOP"},
        {"id": "spectex", "type": "choptoTOP", "pars": {"chop": "$spectrum"}},
        {"id": "vis", "type": "noiseTOP", "pars": {
            "type": "simplex3d", "mono": False, "resolution": [o["w"], o["h"]],
            "amp": {"expr": "0.15 + %s" % drive}, "period": {"expr": "0.8 - 0.5 * %s" % drive},
            "tz": {"expr": "absTime.seconds*0.3"}}},
        {"id": "out", "type": "nullTOP"},
    ]
    wires += [["src", "loud"], ["loud", "mono"], ["mono", "smooth"], ["smooth", "clamp"], ["clamp", "drive"],
              ["src", "spectrum"], ["vis", "out"]]
    return [{"nodes": nodes, "connections": wires}]
