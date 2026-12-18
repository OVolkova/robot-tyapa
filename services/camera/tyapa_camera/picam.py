import io
import logging
import time

from . import config
from .base import Frame, FrameSource

logger = logging.getLogger(__name__)

US_PER_S = 1_000_000
SETTLE_S = 1.0  # the first frames are badly exposed until auto-exposure and white balance converge


class PicameraSource(FrameSource):
    """Picamera2 from apt, seen through the camera venv."""

    def __init__(self):
        try:
            from picamera2 import Picamera2
        except ImportError as e:
            raise RuntimeError(
                f"{e} — the camera venv can't see the apt packages. Recreate it: "
                "rm -rf services/camera/.venv && just sync"
            ) from e

        self._picam = Picamera2(config.CAMERA_INDEX)
        try:
            self._configure_and_start()
        except Exception:
            self._picam.close()  # otherwise the retry finds the device busy
            raise

    def _configure_and_start(self) -> None:
        from libcamera import Transform

        frame_duration_us = int(US_PER_S / config.FPS)
        rotate = config.ROTATE_180
        self._picam.configure(
            self._picam.create_video_configuration(
                main={"size": config.FRAME_SIZE, "format": "RGB888"},
                sensor={"output_size": config.SENSOR_MODE},  # force the full-FOV mode
                transform=Transform(hflip=rotate, vflip=rotate),
                controls={"FrameDurationLimits": (frame_duration_us, frame_duration_us)},
            )
        )
        self._picam.options["quality"] = config.JPEG_QUALITY
        self._picam.start()
        if config.FLICKER_HZ:
            self._set_flicker_period()
        time.sleep(SETTLE_S)

    def _set_flicker_period(self) -> None:
        try:
            from libcamera import controls

            self._picam.set_controls(
                {
                    "AeFlickerMode": controls.AeFlickerModeEnum.Manual,
                    # lights flicker at twice the mains frequency
                    "AeFlickerPeriod": int(US_PER_S / (2 * config.FLICKER_HZ)),
                }
            )
        except Exception as e:  # older libcamera has no flicker control: not fatal
            logger.warning("flicker control unavailable: %s", e)

    def next_jpeg(self) -> Frame:
        request = self._picam.capture_request()
        try:
            # Arrival time, not exposure time: a frame requested as "after now" may have been
            # exposed slightly before now.
            captured_at = time.monotonic()
            buffer = io.BytesIO()
            request.save("main", buffer, format="jpeg")
            return Frame(captured_at, buffer.getvalue())
        finally:
            request.release()  # unreleased requests starve the camera of buffers

    def close(self) -> None:
        try:
            self._picam.stop()
        finally:
            self._picam.close()  # even if stop() fails, or the device stays busy
