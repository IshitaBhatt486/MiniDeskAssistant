"""people: 'face me', the greeter and the focus timer (what they share: who is in front of the camera)."""

from deskbot_interfaces.msg import Detections
from sensor_msgs.msg import CompressedImage

from ..node import SENSOR_QOS, DeskbotNode, run
from ..pictures import TopicCamera


class PeopleNode(DeskbotNode):
    SHORT = "people"

    def setup(self):
        c, r, camera = self.core, self.robot, None
        if self.opt("camera", True):
            camera = TopicCamera(self)
            self.listen(CompressedImage, "camera/image/compressed", camera.on_image, SENSOR_QOS)
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        faces = self.part("faces", c.FaceWatcher, camera)
        r.add("focus", self.part("focus timer", c.FocusTimer, r, faces))
        r.add("people", self.part("face me + greeter", c.People, r, faces))

    def features(self):
        return {k: self.robot.local[k].info() for k in ("focus", "people") if k in self.robot.local}


def main(args=None):
    run(PeopleNode, args=args)


if __name__ == "__main__":
    main()
