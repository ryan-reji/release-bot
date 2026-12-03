"""Notifier interface shared by supported destinations."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Notifier(ABC):
    """Base class for a destination that can publish a release announcement."""

    name: str

    @abstractmethod
    def send(self, video: dict[str, Any], message: str, channel_name: str) -> bool:
        """Send an announcement and return True only when accepted."""
        raise NotImplementedError

    @abstractmethod
    def send_test(self, channel_name: str) -> bool:
        """Send a connectivity test message."""
        raise NotImplementedError
