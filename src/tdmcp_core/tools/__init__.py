"""All tools, registered in one place. The order here is the order agents see."""

from ..registry import Registry
from . import capture, context, data, diagnose, inspect, network, python, search


def build_registry():
    reg = Registry()
    for module in (context, network, inspect, search, diagnose, data, capture, python):
        module.register(reg)
    return reg
