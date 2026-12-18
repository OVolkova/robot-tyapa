import pytest

from tyapa_camera import config
from tyapa_camera.mock import MockSource


@pytest.fixture
def frames_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TEST_FRAMES_DIR", str(tmp_path))
    monkeypatch.setattr(config, "FPS", 1000)
    return tmp_path


def test_cycles_through_the_files_in_order(frames_dir):
    (frames_dir / "b.jpeg").write_bytes(b"B")
    (frames_dir / "a.jpg").write_bytes(b"A")
    source = MockSource()
    assert [source.next_jpeg()[1] for _ in range(3)] == [b"A", b"B", b"A"]
    source.close()


def test_suffix_case_does_not_matter_and_other_files_are_skipped(frames_dir):
    (frames_dir / "IMG.JPG").write_bytes(b"A")
    (frames_dir / "notes.txt").write_bytes(b"no")
    source = MockSource()
    assert [source.next_jpeg()[1] for _ in range(2)] == [b"A", b"A"]


def test_empty_folder_is_an_error(frames_dir):
    with pytest.raises(RuntimeError, match="no JPEGs"):
        MockSource()
