"""list_instances: the TouchDesigners with tdmcp on this computer."""

from .. import instances


def list_instances(env):
    return instances.describe()


def register(reg):
    reg.tool(
        "list_instances",
        "The TouchDesigners running tdmcp on this computer: port, project, build, which one is the hub. "
        "Calls go to the hub; to work in another one, add instance (its port, project name or build) to any "
        "tool's arguments.",
    )(list_instances)
