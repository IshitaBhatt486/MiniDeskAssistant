"""detector: YOLO26n on the camera's newest picture, about 3 times a second -> /deskbot/detections."""

import time

from deskbot_interfaces.msg import Detection, Detections
from rclpy.time import Time
from sensor_msgs.msg import CompressedImage

from ..node import SENSOR_QOS, DeskbotNode, run
from ..pictures import TopicCamera
from ..proxy import Desk


class SimEyes:
    """What SimDetector needs of a robot: where it really stands, and what is on the simulated desk."""

    def __init__(self, robot):
        self.robot, self.hw = robot, Desk(OBJECTS=[])

    @property
    def pose(self):
        return self.robot.odom_pose


class DetectorNode(DeskbotNode):
    SHORT = "detector"
    eyes = None

    def setup(self):
        model, threads = self.opt("model", ""), int(self.opt("threads", self.core.DETECT_THREADS))
        self.pub = self.create_publisher(Detections, "/deskbot/detections", 10)
        self.sent = 0
        if self.robot.hw.mode == "simulation" and not model:
            self.eyes = SimEyes(self.robot)
            self.load_desk(self.others["base"])
            det = self.part("object detection", self.core.SimDetector, self.eyes)
        else:
            camera = TopicCamera(self)
            self.listen(CompressedImage, "camera/image/compressed", camera.on_image, SENSOR_QOS)
            det = self.part("object detection", self.core.Detector, camera, model=model or None,
                            threads=max(1, threads))
        self.robot.add("detector", det)
        if det is not None:
            self.every(0.03, self.publish_new)

    def load_desk(self, base):
        self.eyes.hw.OBJECTS = [(o[0], tuple(o[1]), o[2]) for o in (base.get("hw") or {}).get("objects", [])]

    def on_features(self, node, data):
        if node == "base" and self.eyes is not None:
            self.load_desk(data)

    def publish_new(self):
        d = self.robot.detector
        with d._lock:
            runs, dets, t, size = d.runs, list(d.detections), d.det_time, d.frame_size
        if runs == self.sent:
            return
        self.sent = runs
        msg = Detections(run=runs, image_width=size[0], image_height=size[1])
        now, age = self.get_clock().now(), time.monotonic() - t
        msg.header.stamp = Time(nanoseconds=now.nanoseconds - int(age * 1e9), clock_type=now.clock_type).to_msg()
        msg.header.frame_id = "camera"
        for e in dets:
            x1, y1, x2, y2 = (int(v) for v in e["box"])
            msg.detections.append(Detection(label=e["label"], score=float(e["score"]), x1=x1, y1=y1, x2=x2, y2=y2,
                                            bearing_deg=float(e["bearing_deg"]), size=float(e["size"])))
        self.pub.publish(msg)

    def features(self):
        d = self.robot.local.get("detector")
        return {"vision": d.info()} if d else {}


def main(args=None):
    run(DetectorNode, args=args)


if __name__ == "__main__":
    main()
