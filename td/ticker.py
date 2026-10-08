"""tdmcp: Execute DAT, synced to td/ticker.py (embedded in a release).

Every 30 frames tdmcp looks at the other TouchDesigners: leaves a port another TD holds, takes the base
port over when the hub closes, updates the frog's tooltip. The work is in tdmcp_core.instances."""


def onFrameStart(frame):
    if absTime.frame % 30 == 0:  # not the timeline's frame: that one stands still while it is paused
        try:
            import tdmcp_core.instances as instances  # on sys.path once the callbacks DAT has loaded tdmcp
        except ImportError:
            return
        instances.heartbeat(parent())
    return
