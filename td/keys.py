"""tdmcp: Keyboard In DAT callbacks for the launcher (synced to td/keys.py).

Two Keyboard In DATs share these callbacks: "keys" hears TD's main window (the hotkey, copy paths),
"keys_launcher" hears the launcher window. The bridge in the callbacks DAT does the work."""


def onKey(dat, keyInfo):
    if keyInfo.state:
        op("callbacks").module.handle_key(keyInfo, dat.name)
    return


def onShortcut(dat, shortcutName, time):
    return
