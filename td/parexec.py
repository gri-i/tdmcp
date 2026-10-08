"""tdmcp: Parameter Execute DAT for the component's buttons (synced to td/parexec.py).

The work happens in the callbacks DAT's bridge, which owns the loaded tdmcp_core package."""


def onPulse(par):
    op("callbacks").module.handle_pulse(par.name)


def onValueChange(par, prev):
    module = op("callbacks").module
    if hasattr(module, "setting_changed"):
        module.setting_changed(par)
    elif par.name == "Port":
        module.refresh_status()
