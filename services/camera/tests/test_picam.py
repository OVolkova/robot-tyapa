import sys
from unittest.mock import MagicMock

import pytest

from tyapa_camera import picam


@pytest.fixture
def device(monkeypatch):
    """Fakes the apt-only modules; returns the object that Picamera2() gives back."""
    picamera2 = MagicMock()
    monkeypatch.setitem(sys.modules, "picamera2", picamera2)
    monkeypatch.setitem(sys.modules, "libcamera", MagicMock())
    monkeypatch.setattr(picam, "SETTLE_S", 0)
    return picamera2.Picamera2.return_value


def test_next_jpeg_returns_the_frame_and_releases_the_request(device):
    request = device.capture_request.return_value
    request.save.side_effect = lambda stream, buffer, format: buffer.write(b"jpeg")
    assert picam.PicameraSource().next_jpeg().jpeg == b"jpeg"
    request.release.assert_called_once()


def test_failed_start_closes_the_device(device):
    device.start.side_effect = RuntimeError("no start")
    with pytest.raises(RuntimeError, match="no start"):
        picam.PicameraSource()
    device.close.assert_called_once()


def test_close_releases_the_device_even_if_stop_fails(device):
    source = picam.PicameraSource()
    device.stop.side_effect = RuntimeError("no stop")
    with pytest.raises(RuntimeError, match="no stop"):
        source.close()
    device.close.assert_called_once()


def test_missing_flicker_control_is_not_fatal(device, caplog):
    device.set_controls.side_effect = RuntimeError("unknown control")
    picam.PicameraSource()
    assert "flicker control unavailable" in caplog.text


def test_missing_apt_packages_say_how_to_fix_it(monkeypatch):
    monkeypatch.setitem(sys.modules, "picamera2", None)  # makes the import fail
    with pytest.raises(RuntimeError, match="just sync"):
        picam.PicameraSource()
