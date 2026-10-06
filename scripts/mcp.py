#!/usr/bin/env python3
"""Call a tdmcp tool from the command line (for development and checks).

  scripts/mcp.py get_context
  scripts/mcp.py list_ops '{"path": "/project1", "depth": 1}'
  echo 'print(op("noise1"))' | scripts/mcp.py exec_python -     # code from stdin
  scripts/mcp.py screenshot_top '{"path": "noise1"}'             # image -> /tmp/tdmcp_shot.png

Exit code: 0 ok, 1 tool error, 2 protocol error.
"""

import base64
import json
import os
import tempfile
import sys
import urllib.request

PORT = int(os.environ.get("TDMCP_PORT", "40500"))
SHOT = os.path.join(tempfile.gettempdir(), "tdmcp_shot.png")


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": args}}).encode()
    request = urllib.request.Request("http://127.0.0.1:%d/mcp" % PORT, data=body,
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def main():
    name = sys.argv[1]
    raw = sys.argv[2] if len(sys.argv) > 2 else "{}"
    args = {"code": sys.stdin.read()} if raw == "-" else json.loads(raw)
    out = call(name, args)
    if "error" in out:
        print("RPC ERROR:", out["error"])
        sys.exit(2)
    result = out["result"]
    for item in result["content"]:
        if item["type"] == "text":
            print(item["text"])
        else:
            with open(SHOT, "wb") as fh:
                fh.write(base64.b64decode(item["data"]))
            print("[%s saved to %s]" % (item.get("mimeType"), SHOT))
    sys.exit(1 if result.get("isError") else 0)


if __name__ == "__main__":
    main()
