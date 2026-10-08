"""All tools, registered in one place. The order here is the order agents see."""

from ..registry import Registry
from . import (
    build, capture, context, data, diagnose, edit, hints, inspect, instances, layout, network, python, recipe,
    search,
)


def build_registry():
    reg = Registry()
    modules = (context, instances, network, inspect, search, diagnose, data, capture, hints, edit, build, layout, recipe,
               python)
    for module in modules:
        module.register(reg)
    return reg
