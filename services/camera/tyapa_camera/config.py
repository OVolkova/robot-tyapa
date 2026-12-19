import os

BACKEND = os.getenv("CAMERA_BACKEND", "picamera2")  # picamera2 | mock
CAMERA_INDEX = 0
# What the LLM receives: enough to read a mug label at 1 m, small enough to upload quickly.
FRAME_SIZE = (768, 432)
SENSOR_MODE = (2304, 1296)  # full FOV (120° horizontal), 2x2 binned; 1536x864 is CROPPED
FPS = 5  # low on purpose: little CPU, still a fresh frame every 200 ms
JPEG_QUALITY = 80  # keeps a frame around 40-60 KB without visible artefacts
ROTATE_180 = os.getenv("CAMERA_ROTATE_180", "1") == "1"  # the camera sits upside down on the dog
FLICKER_HZ = 50  # UK mains, to avoid banding under indoor lights; 0 = off
HISTORY_S = 3.0
OPEN_RETRY_S = 10  # must stay below STALL_EXIT_S, or waiting to retry looks like a hang
REOPEN_DELAY_S = 1  # after a failure, so a persistent fault doesn't spin the CPU
TEST_FRAMES_DIR = os.getenv("TEST_FRAMES_DIR", "test_frames")  # mock backend

# `frame` command: how long to wait for a frame. The server is single-threaded, so keep it short.
# The field is `wait_s` because Client.call() keeps `timeout_s` for itself. MAX_WAIT_S stays
# below the client's default timeout, so a long wait still gets a reply.
DEFAULT_WAIT_S = 1.0
MAX_WAIT_S = 1.5

# About 10 missed frames: report "stalled" instead of serving old pictures.
STALE_S = 2.0
# Capture thread stuck this long -> exit so systemd restarts us. Keep above ~25 s: faster
# restarts would hit the unit's StartLimitBurst and leave the service stopped.
STALL_EXIT_S = 30
