"""dashboard: the web page, and everything that uses the browser as speaker or camera: sounds, voice, dance,
gestures and rock paper scissors."""

from deskbot_interfaces.msg import Detections
from sensor_msgs.msg import CompressedImage
from std_msgs.msg import String

from ..convert import NODES
from ..mapview import MapView
from ..node import SENSOR_QOS, DeskbotNode, run
from ..pictures import TopicCamera


class DashboardNode(DeskbotNode):
    SHORT = "dashboard"
    view = None
    servers = ()

    def setup(self):
        c, r = self.core, self.robot
        host, port = self.opt("host", "0.0.0.0"), int(self.opt("port", 8080))
        https_port = int(self.opt("https_port", c.HTTPS_PORT))
        self.view = MapView(self)
        r.camera = camera = TopicCamera(self, decode=False)
        camera.overlay = self.draw_boxes
        self.listen(CompressedImage, "camera/image/compressed", camera.on_image, SENSOR_QOS)
        self.listen(CompressedImage, "oled/image", r.oled.on_image, 1)
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        for name, title, make in (("sounds", "sound effects", c.Sounds), ("voice", "voices", c.Voice),
                                  ("rps", "rock paper scissors", c.RockPaperScissors),
                                  ("gestures", "gestures", c.Gestures), ("dance", "dance", c.Dance)):
            r.add(name, self.part(title, make, r))
        self.listen(String, "/deskbot/sound", lambda m: r.sounds.play(m.data))
        r.slam = SlamView(self)                      # the page asks it for the uncorrected trail
        c.collect_notes = lambda robot, camera: self.all_notes()       # the page shows the notes of every node
        r.dashboard_host, r.dashboard_port = host, port
        server = c.start_dashboard(r, camera, host, port)
        if server is None:
            raise RuntimeError(f"port {port} is in use (is simplified_code.py or an old dashboard still running?)")
        self.servers = [server]
        r.dashboard_on = True
        https = c.start_https(r, camera, host, https_port) if https_port else None
        if https is not None:
            self.servers.append(https)
        r.https_port = https_port if https is not None else None
        self.get_logger().info("\n" + c.dashboard_links(host, port, r.https_port))

    def draw_boxes(self, img):
        return self.core.Detector.draw(self.robot.detector, img)

    def on_features(self, node, data):
        if self.view is not None:
            self.view.on_features(node, data)

    def features(self):
        return {name: feature.info() for name, feature in self.robot.local.items()}

    def all_notes(self):
        notes = self.notes()
        for node in NODES:
            if node == self.SHORT:
                continue
            if self.alive(node):
                notes += self.others.get(node, {}).get("notes") or []
            elif node in self.seen:
                notes.append({"feature": f"{node} node", "level": "error", "msg": "stopped answering"})
            else:
                notes.append({"feature": f"{node} node", "level": "info", "msg": "not started"})
        return notes

    def shutdown(self):
        for server in self.servers:
            server.shutdown()
            server.server_close()


class SlamView:
    def __init__(self, node):
        self.node = node

    def trail(self):
        return self.node.feature("mapping", "raw_trail") or []


def main(args=None):
    run(DashboardNode, args=args)


if __name__ == "__main__":
    main()
