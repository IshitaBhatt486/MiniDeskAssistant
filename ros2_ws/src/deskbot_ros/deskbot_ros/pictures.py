"""TopicCamera: looks like the Camera of simplified_code.py, but its pictures come from /camera/image/compressed."""

import threading
import time

STALE_S = 3.0


class TopicCamera:
    def __init__(self, node, decode=True):
        """decode=False: `frame` is only used to ask "is there a picture?" (the dashboard), so it stays a JPEG."""
        self.node, self.decode = node, decode
        self.jpeg = None                             # for the web page: with boxes while someone watches
        self.frame_id, self.viewers, self.want_until = 0, 0, 0.0
        self.overlay = None                          # fn(picture) -> picture, like Camera.overlay
        self._raw, self._t = None, -1e9
        self._decoded, self._decoded_id = None, -1
        self._lock = threading.Lock()

    def on_image(self, msg):
        raw = bytes(msg.data)
        watched = self.viewers > 0 or time.monotonic() < self.want_until
        self.jpeg = self._draw(raw) if watched and self.overlay is not None else raw
        self._raw, self._t = raw, time.monotonic()
        self.frame_id += 1

    def _draw(self, raw):
        try:
            import cv2
            import numpy as np

            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            out = self.overlay(img)
            if out is img:                           # nothing to draw
                return raw
            return cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()
        except Exception as exc:                     # a drawing problem must not stop the video
            self.overlay = None
            self.node.get_logger().warning(f"boxes on the video are off: {exc}")
            return raw

    @property
    def frame(self):
        if self._raw is None or time.monotonic() - self._t > STALE_S:
            return None
        if not self.decode:
            return self._raw
        with self._lock:
            if self._decoded_id != self.frame_id:
                import cv2
                import numpy as np

                self._decoded_id = self.frame_id
                self._decoded = cv2.imdecode(np.frombuffer(self._raw, np.uint8), cv2.IMREAD_COLOR)
            return self._decoded

    def _info(self):
        return self.node.feature("camera", "camera") or {}

    @property
    def status(self):
        return self._info().get("status") or "the camera node is not running"

    @property
    def invert(self):
        return bool(self._info().get("invert"))

    def watch(self, delta):
        with self._lock:
            self.viewers += delta

    def snapshot(self, timeout=1.0):
        self.want_until = time.monotonic() + 3.0
        n, end = self.frame_id, time.monotonic() + timeout
        while self.frame_id == n and self._raw is not None and time.monotonic() < end:
            time.sleep(0.02)
        return self.jpeg if time.monotonic() - self._t <= STALE_S else None
