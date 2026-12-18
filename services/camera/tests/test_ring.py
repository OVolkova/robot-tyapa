import threading
import time

from tyapa_camera.base import Frame
from tyapa_camera.ring import FrameRing


def _ring(*times: float) -> FrameRing:
    ring = FrameRing(history_s=3, fps=5)
    for t in times:
        ring.put(Frame(t, f"jpg{t}".encode()))
    return ring


def test_no_after_returns_newest():
    assert _ring(1.0, 2.0, 3.0).get(None, 0) == (3.0, b"jpg3.0")


def test_after_returns_first_frame_at_or_after():
    assert _ring(1.0, 2.0, 3.0).get(1.5, 0) == (2.0, b"jpg2.0")
    assert _ring(1.0, 2.0, 3.0).get(2.0, 0) == (2.0, b"jpg2.0")


def test_old_frames_fall_out_of_the_buffer():
    ring = _ring(*(float(i) for i in range(100)))
    assert ring.get(0.0, 0) == (84.0, b"jpg84.0")  # 3 s * 5 fps + 1 = 16 frames kept


def test_times_out_when_no_frame_is_new_enough():
    assert _ring(1.0).get(5.0, 0.01) is None
    assert _ring().get(None, 0) is None


def test_waits_for_a_later_frame():
    ring = _ring(1.0)
    timer = threading.Timer(0.05, ring.put, (Frame(6.0, b"new"),))
    timer.start()
    t0 = time.monotonic()
    assert ring.get(5.0, 2.0) == (6.0, b"new")
    assert time.monotonic() - t0 < 1.5
    timer.join()


def test_clear_empties_the_buffer():
    ring = _ring(1.0)
    ring.clear()
    assert ring.get(None, 0) is None
