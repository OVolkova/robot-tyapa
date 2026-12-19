import itertools
import time
from pathlib import Path

from . import config
from .base import Frame, FrameSource

JPEG_SUFFIXES = {".jpg", ".jpeg"}


class MockSource(FrameSource):
    """Stands in for the camera on a laptop by cycling through the JPEGs in TEST_FRAMES_DIR.

    Files are served as they are, so the size in a `frame` reply is only right for 768x432 ones.
    """

    def __init__(self):
        # not glob("*.jpg"): that is case-sensitive, and phones often write .JPG
        paths = sorted(
            path
            for path in Path(config.TEST_FRAMES_DIR).glob("*")
            if path.suffix.lower() in JPEG_SUFFIXES
        )
        if not paths:
            raise RuntimeError(f"no JPEGs in {config.TEST_FRAMES_DIR}/")
        self._paths = itertools.cycle(paths)

    def next_jpeg(self) -> Frame:
        time.sleep(1 / config.FPS)
        path = next(self._paths)
        return Frame(time.monotonic(), path.read_bytes())

    def close(self) -> None:
        pass
