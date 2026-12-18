"""oled: the eyes, status page and texts on the screen, and the same picture for the dashboard (oled/image)."""

from array import array

from deskbot_interfaces.msg import Detections, Display
from sensor_msgs.msg import CompressedImage

from ..node import DeskbotNode, run


class OledNode(DeskbotNode):
    SHORT = "oled"

    def setup(self):
        r = self.robot
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        oled = self.part("OLED screen", self.core.Oled, r, int(self.opt("dashboard_port", 8080)),
                         driver=self.opt("driver", "ssd1306"), address=int(self.opt("address", "0x3C"), 0),
                         rotate=int(self.opt("rotate", 0)))
        r.add("oled", oled)
        self.pub = self.create_publisher(CompressedImage, "oled/image", 1)
        if oled is not None:
            self.listen(Display, "/deskbot/display", self.on_display)
            self.every(0.1, self.publish_picture)

    def on_display(self, msg):
        if msg.mood:
            self.robot.oled.mood(msg.mood, msg.mood_s)
        if msg.text:
            self.robot.oled.say(msg.text, msg.text_s)

    def publish_picture(self):
        if self.pub.get_subscription_count() == 0:
            return
        png = self.robot.oled.png_bytes()
        if png:                                      # unchanged pictures too: a dashboard that starts later needs one
            self.pub.publish(CompressedImage(format="png", data=array("B", png)))

    def features(self):
        o = self.robot.local.get("oled")
        return {"oled": o.info()} if o else {}


def main(args=None):
    run(OledNode, args=args)


if __name__ == "__main__":
    main()
