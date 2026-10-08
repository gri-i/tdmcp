"""tdmcp: Execute DAT, synced to td/ticker.py (embedded in a release).

Every 30 frames it lets tdmcp look at the other TouchDesigners: leave a port another TD holds, take the
base port over when the hub closes, update the frog's tooltip. The work is in the callbacks DAT."""


def onFrameStart(frame):
    if frame % 30 == 0:
        op("callbacks").module.instances_tick()
    return
