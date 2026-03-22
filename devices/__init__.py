"""Device adapter registry for Rover dashboard."""

from typing import Dict, Type
from .base import DeviceAdapter

_registry: Dict[str, Type[DeviceAdapter]] = {}


def register(name: str):
    """Decorator to register a device adapter class."""
    def decorator(cls: Type[DeviceAdapter]):
        _registry[name] = cls
        return cls
    return decorator


def get_adapter(name: str) -> Type[DeviceAdapter]:
    return _registry[name]


def list_adapters():
    return list(_registry.keys())
