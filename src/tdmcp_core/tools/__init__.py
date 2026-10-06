"""All tools, registered in one place. The order here is the order agents see."""

from ..registry import Registry
from . import build, capture, context, data, diagnose, edit, inspect, layout, network, python, search


def build_registry():
    reg = Registry()
    for module in (context, network, inspect, search, diagnose, data, capture, edit, build, layout, python):
        module.register(reg)
    return reg
