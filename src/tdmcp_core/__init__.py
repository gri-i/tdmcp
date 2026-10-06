"""tdmcp: MCP server that runs inside TouchDesigner.

The package never imports TouchDesigner's `td` module. Everything TD-specific
arrives through an `Env` object built by the Web Server DAT callbacks, so the
core can be tested with plain Python.
"""

VERSION = "0.3.0"
SERVER_NAME = "tdmcp"

# Oldest TouchDesigner build we support: 2025.32050 fixed a CPU regression in
# the Web Server DAT that 2025.31550 introduced.
MIN_BUILD = (2025, 32050)
