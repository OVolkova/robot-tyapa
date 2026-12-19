import time
from unittest.mock import MagicMock, patch

import pytest

from tyapa_camera import config, service
from tyapa_camera.base import Frame
from tyapa_camera.mock import MockSource


class _Stop(BaseException):
    """Breaks out of the endless capture loop."""


@pytest.fixture
def camera():
    camera = service.Camera()
    camera._status = "ok"
    return camera


def _put(camera: service.Camera, jpeg: bytes = b"jpeg") -> float:
    t = time.monotonic()
    camera._ring.put(Frame(t, jpeg))
    camera._last_progress_at = t
    return t


def test_frame_returns_reply_and_jpeg(camera):
    t = _put(camera)
    reply, jpeg = camera.on_frame({})
    assert reply["ok"]
    assert reply["t"] == t
    assert (reply["w"], reply["h"]) == config.FRAME_SIZE
    assert 0 <= reply["age_s"] < 1
    assert jpeg == b"jpeg"


def test_frame_when_camera_is_unavailable(camera):
    camera._status = "camera unavailable: nope"
    reply = camera.on_frame({})
    assert not reply["ok"]
    assert reply["error"] == "camera unavailable: nope"


def test_frame_times_out(camera):
    t = _put(camera)
    reply = camera.on_frame({"after": t + 100, "wait_s": 0.01})
    assert reply["error"] == "no frame in time"


@pytest.mark.parametrize(
    ("requested", "used"),
    [(None, config.DEFAULT_WAIT_S), (0.5, 0.5), (60, config.MAX_WAIT_S), (-1, 0.0)],
)
def test_wait_is_defaulted_and_clamped(camera, requested, used):
    camera._ring.get = MagicMock(return_value=None)
    camera.on_frame({"wait_s": requested})
    camera._ring.get.assert_called_once_with(None, used)


@pytest.mark.parametrize(
    "msg",
    [{"after": "now"}, {"after": True}, {"wait_s": "1"}, {"wait_s": float("nan")}],
)
def test_bad_input_is_rejected(camera, msg):
    reply = camera.on_frame(msg)
    assert not reply["ok"]
    assert "must be a number" in reply["error"]


def test_stalled_camera_does_not_serve_old_frames(camera):
    _put(camera)
    camera._last_progress_at -= config.STALE_S + 1
    assert camera.on_ping({})["status"].startswith("stalled")
    assert camera.on_frame({})["error"].startswith("stalled")


def test_ping_reports_status(camera):
    reply = camera.on_ping({})
    assert reply["ok"]
    assert reply["status"] == "ok"


@pytest.mark.parametrize("status", ["ok", "starting", "capture failed: x"])
def test_tick_exits_when_the_capture_thread_is_stuck(camera, status):
    """Covers a hung read ("ok"), open ("starting") and close ("capture failed")."""
    camera._status = status
    with (
        patch.object(service.os, "_exit") as mock_exit,
        patch.object(service.logging, "shutdown"),
    ):
        camera.tick()
        mock_exit.assert_not_called()
        camera._last_progress_at -= config.STALL_EXIT_S + 1
        camera.tick()
        mock_exit.assert_called_once_with(1)


def test_capture_loop_retries_when_the_camera_will_not_open():
    camera = service.Camera()
    camera._last_progress_at -= config.STALL_EXIT_S + 1
    with (
        patch.object(service, "open_source", side_effect=[RuntimeError("busy"), _Stop]),
        patch.object(service.time, "sleep") as sleep,
        pytest.raises(_Stop),
    ):
        camera.capture_loop()
    assert camera.current_status() == "camera unavailable: busy"
    assert camera._seconds_without_progress() < 1  # retrying is not being stuck
    sleep.assert_called_once_with(config.OPEN_RETRY_S)


def test_capture_loop_stores_frames_then_drops_them_after_a_failure():
    camera = service.Camera()
    source = MagicMock()
    source.next_jpeg.side_effect = [Frame(1.0, b"a"), OSError("cable")]
    source.close.side_effect = OSError("already gone")
    with (
        patch.object(service, "open_source", side_effect=[source, _Stop]),
        patch.object(service.time, "sleep"),
        patch.object(camera._ring, "put", wraps=camera._ring.put) as put,
        pytest.raises(_Stop),
    ):
        camera.capture_loop()
    put.assert_called_once_with(Frame(1.0, b"a"))
    assert camera._ring.get(None, 0) is None
    assert camera.current_status() == "capture failed: cable"
    source.close.assert_called_once()


def test_open_source_mock(tmp_path, monkeypatch):
    (tmp_path / "a.jpg").write_bytes(b"A")
    monkeypatch.setattr(config, "BACKEND", "mock")
    monkeypatch.setattr(config, "TEST_FRAMES_DIR", str(tmp_path))
    assert isinstance(service.open_source(), MockSource)


def test_open_source_picamera(monkeypatch):
    monkeypatch.setattr(config, "BACKEND", "picamera2")
    with patch("tyapa_camera.picam.PicameraSource") as source:
        assert service.open_source() is source.return_value


def test_main_starts_capture_and_serves():
    with (
        patch.object(service, "setup_logging"),
        patch.object(service, "Server") as server,
        patch.object(service.threading, "Thread") as thread,
    ):
        service.main()
    thread.return_value.start.assert_called_once()
    assert set(server.call_args.args[1]) == {"frame", "ping"}
    server.return_value.serve_forever.assert_called_once()
