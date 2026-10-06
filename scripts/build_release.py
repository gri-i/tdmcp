"""Build release/tdmcp.tox and release/tdmcp-<version>.tox: the component with its code embedded.

Run inside TouchDesigner (Textport, or tdmcp's exec_python), as one line:

    TDMCP_REPO = '/path/to/tdmcp'; exec(open(TDMCP_REPO + '/scripts/build_release.py').read())

The component is built inside a COMP with cooking off, so its server never starts here, saved, and
removed again. The open project is not otherwise changed.
"""

import os
import shutil

TDMCP_BUILD_ONLY = True
exec(open(os.path.join(TDMCP_REPO, "bootstrap.py"), encoding="utf-8").read())


def _tdmcp_build_release(repo):
    repo = os.path.abspath(os.path.expanduser(repo))
    workshop = op("/").create(baseCOMP, "tdmcp_release_build")
    workshop.allowCooking = False
    try:
        comp = _tdmcp_bootstrap(repo, host=workshop, embed=True)
        version = comp.par.Version.eval()
        out_dir = os.path.join(repo, "release")
        os.makedirs(out_dir, exist_ok=True)
        versioned = os.path.join(out_dir, "tdmcp-%s.tox" % version)
        comp.save(versioned)
        shutil.copyfile(versioned, os.path.join(out_dir, "tdmcp.tox"))
        print("tdmcp: built %s (%d bytes) and release/tdmcp.tox" % (versioned, os.path.getsize(versioned)))
        return versioned
    finally:
        workshop.destroy()


_tdmcp_build_release(TDMCP_REPO)
