"""Camera service: keeps the last few seconds of frames and hands them out on request."""

import contextlib
import logging
import math
import os
import threading
import time

from tyapa_protocol import endpoints as ep
from tyapa_protocol import messages as m
from tyapa_protocol import setup_logging
from tyapa_protocol.transport import Server

from . import config
from .base import FrameSource
from .ring import FrameRing

logger = logging.getLogger(__name__)


def open_source() -> FrameSource:
    # imported here because picam only works where apt's Picamera2 exists (the Pi)
    if config.BACKEND == "mock":
        from .mock import MockSource

        return MockSource()
    from .picam import PicameraSource

    return PicameraSource()


def _is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class Camera:
    def __init__(self):
        self._ring = FrameRing(config.HISTORY_S, config.FPS)
        self._status = "starting"
        # last time the capture thread got somewhere; it stops moving if a camera call hangs
        self._last_progress_at = time.monotonic()

    def _mark_progress(self) -> None:
        self._last_progress_at = time.monotonic()

    def _seconds_without_progress(self) -> float:
        return time.monotonic() - self._last_progress_at

    def current_status(self) -> str:
        stalled_seconds = self._seconds_without_progress()
        if self._status == "ok" and stalled_seconds > config.STALE_S:
            return f"stalled: no frame for {stalled_seconds:.0f} s"
        return self._status

    # -- capture thread: owns the camera --
    def capture_loop(self) -> None:
        """Runs forever; reopens the camera if anything goes wrong."""
        while True:
            self._mark_progress()
            try:
                source = open_source()
            except Exception as e:
                self._status = f"camera unavailable: {e}"
                logger.error("%s — retrying in %d s", self._status, config.OPEN_RETRY_S)
                time.sleep(config.OPEN_RETRY_S)
                continue
            width, height = config.FRAME_SIZE
            logger.info(
                "camera: %s started %dx%d @ %d fps", config.BACKEND, width, height, config.FPS
            )
            try:
                self._stream(source)
            except Exception as e:
                self._status = f"capture failed: {e}"
                self._ring.clear()  # never hand out pictures from before the failure
                logger.exception("capture failed — reopening")
                self._mark_progress()
                with contextlib.suppress(Exception):
                    source.close()
                time.sleep(config.REOPEN_DELAY_S)

    def _stream(self, source: FrameSource) -> None:
        """Copy frames into the ring until the source raises."""
        self._mark_progress()
        self._status = "ok"
        while True:
            frame = source.next_jpeg()
            self._ring.put(frame)
            self._last_progress_at = frame.captured_at

    # -- commands (main thread) --
    def on_frame(self, msg):
        after = msg.get("after")
        if after is not None and not _is_number(after):
            return m.error(f"after must be a number, got {after!r}")
        wait_s = msg.get("wait_s")
        if wait_s is None:
            wait_s = config.DEFAULT_WAIT_S
        elif not _is_number(wait_s):
            return m.error(f"wait_s must be a number, got {wait_s!r}")
        status = self.current_status()
        if status != "ok":
            return m.error(status)
        frame = self._ring.get(after, min(max(wait_s, 0.0), config.MAX_WAIT_S))
        if frame is None:
            return m.error("no frame in time")
        width, height = config.FRAME_SIZE
        age_s = round(time.monotonic() - frame.captured_at, 3)
        return m.ok(t=frame.captured_at, age_s=age_s, w=width, h=height), frame.jpeg

    def on_ping(self, msg):
        return m.ok(service="camera", status=self.current_status())

    def tick(self):
        """A hung camera call can't be interrupted from outside: exit and let systemd restart."""
        stalled_s = self._seconds_without_progress()
        if stalled_s > config.STALL_EXIT_S:
            logger.critical("camera stuck for %.0f s — exiting so the service restarts", stalled_s)
            logging.shutdown()
            os._exit(1)  # a normal exit could wait on the stuck camera threads


def main():
    setup_logging()
    camera = Camera()
    threading.Thread(target=camera.capture_loop, daemon=True, name="capture").start()
    logger.info("camera service ready")
    Server(
        ep.bind_addr(ep.CAMERA_CMD),
        {"frame": camera.on_frame, "ping": camera.on_ping},
        "camera",
    ).serve_forever(tick=camera.tick)
