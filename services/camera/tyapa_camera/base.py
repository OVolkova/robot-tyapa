from abc import ABC, abstractmethod
from typing import NamedTuple


class Frame(NamedTuple):
    captured_at: float  # time.monotonic()
    jpeg: bytes


class FrameSource(ABC):
    """Where frames come from. Only the capture thread touches it."""

    @abstractmethod
    def next_jpeg(self) -> Frame:
        """Block until the next frame."""

    @abstractmethod
    def close(self) -> None:
        """Release the device so it can be opened again."""
