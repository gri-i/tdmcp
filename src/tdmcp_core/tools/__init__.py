"""All tools, registered in one place."""

from ..registry import Registry
from . import context, network


def build_registry():
    reg = Registry()
    for module in (context, network):
        module.register(reg)
    return reg
