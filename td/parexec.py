"""tdmcp: Parameter Execute DAT for the component's buttons (synced to td/parexec.py).

The work happens in the callbacks DAT's bridge, which owns the loaded tdmcp_core package."""


def onPulse(par):
    op("callbacks").module.handle_pulse(par.name)


def onValueChange(par, prev):
    if par.name == "Port":
        op("callbacks").module.refresh_status()
