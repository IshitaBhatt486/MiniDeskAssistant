"""camera: the Pi camera or a webcam -> camera/image/compressed (JPEG, about 10 a second), and photos."""

from array import array

from sensor_msgs.msg import CompressedImage

from ..node import SENSOR_QOS, DeskbotNode, run


class CameraNode(DeskbotNode):
    SHORT = "camera"
    NEEDS_BASE = False

    def setup(self):
        source = self.opt("source", "")              # "" = Pi camera, else webcam 0; or a video URL for OpenCV
        self.pub = self.create_publisher(CompressedImage, "camera/image/compressed", SENSOR_QOS)
        self.camera = self.robot.add("camera", self.part("camera", self.make_camera, source,
                                                         not self.opt("no_invert", False)))
        self.last, self.watching = None, False
        if self.camera is not None:
            self.every(0.04, self.publish_picture)

    def make_camera(self, source, invert):
        base = self.core.Camera
        if not source:
            return base(enabled=True, invert=invert)

        class UrlCamera(base):
            def _open(self):
                import cv2

                cap = cv2.VideoCapture(source)
                if not cap.isOpened():
                    raise RuntimeError(f"cannot open {source}")

                def read():
                    ok, img = cap.read()
                    if not ok:
                        raise RuntimeError("no more pictures")
                    return img
                return source, read, cap.release
        return UrlCamera(enabled=True, invert=invert)

    def publish_picture(self):
        wanted = self.pub.get_subscription_count() > 0
        if wanted != self.watching:                  # JPEGs are only made while someone listens
            self.watching = wanted
            self.camera.watch(1 if wanted else -1)
        jpeg = self.camera.jpeg
        if not wanted or jpeg is None or jpeg is self.last:
            return
        self.last = jpeg
        msg = CompressedImage(format="jpeg", data=array("B", jpeg))
        msg.header.stamp, msg.header.frame_id = self.get_clock().now().to_msg(), "camera"
        self.pub.publish(msg)

    def features(self):
        c = self.robot.local.get("camera")
        return {"camera": {"status": c.status, "invert": c.invert, "live": c.frame is not None}} if c else {}


def main(args=None):
    run(CameraNode, args=args)


if __name__ == "__main__":
    main()
