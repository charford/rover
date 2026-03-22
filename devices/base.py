"""Base class for device adapters."""

from abc import ABC, abstractmethod
from typing import Any, Dict


class DeviceAdapter(ABC):
    """Base class for all device adapters.

    Subclasses implement BLE advertisement handling and push updates
    to the dashboard via the `on_update` callback.
    """

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.address: str = config["address"]
        self.name: str = config.get("name", self.address)
        self.device_type: str = "unknown"
        self.data: Dict[str, Any] = {}
        self.connected: bool = False
        self._on_update = None

    def set_update_callback(self, callback):
        """Set the callback invoked when new data arrives."""
        self._on_update = callback

    def _push_update(self):
        """Push current data to the dashboard."""
        if self._on_update:
            self._on_update(self.device_type, self.name, self.get_state())

    def get_state(self) -> Dict[str, Any]:
        """Return current device state for the frontend."""
        return {
            "device_type": self.device_type,
            "name": self.name,
            "address": self.address,
            "connected": self.connected,
            "data": self.data,
        }

    @abstractmethod
    def on_advertisement(self, ble_device, advertisement_data):
        """Handle a BLE advertisement. Called by the shared scanner."""
        ...
