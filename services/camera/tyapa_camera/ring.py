import collections
import threading
import time

from .base import Frame


class FrameRing:
    """Recent frames, so a caller can ask for one from a moment already past
    (e.g. when the user stopped speaking, before transcription finished).
    """

    def __init__(self, history_s: float, fps: int):
        # + 1: N seconds spans N * fps + 1 frames, counting both ends
        self._frames: collections.deque[Frame] = collections.deque(maxlen=int(history_s * fps) + 1)
        self._new_frame = threading.Condition()

    def put(self, frame: Frame) -> None:
        with self._new_frame:
            self._frames.append(frame)
            self._new_frame.notify_all()

    def clear(self) -> None:
        with self._new_frame:
            self._frames.clear()

    def get(self, after: float | None, timeout_s: float) -> Frame | None:
        """First frame captured at/after `after` (waits up to timeout_s for it).

        after=None -> the newest frame. If `after` is older than the buffer, the oldest frame.
        """
        deadline = time.monotonic() + timeout_s
        with self._new_frame:
            while True:
                if self._frames:
                    if after is None:
                        return self._frames[-1]
                    for frame in self._frames:
                        if frame.captured_at >= after:
                            return frame
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                self._new_frame.wait(remaining)
