"""The ROS 2 nodes of ros2_ws in simulation, on the stand-in rclpy of fake_ros.py. See docs/software/ros2.md.

    python -m unittest tests.test_ros2_nodes -v        (about a minute)

All ten nodes run in this one process with a copy of simplified_code.py in a temporary folder, so nothing of the real
robot's saved data is read or changed. No AI service is called.
"""

import json
import math
import os
import random
import shutil
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "ros2_ws" / "src" / "deskbot_ros"), str(ROOT / "tests")]

import fake_ros  # noqa: E402
from fake_ros import NET  # noqa: E402

PORT = 18080
NODES = {}
TMP = None


def wait_for(test, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        value = test()
        if value:
            return value
        time.sleep(0.02)
    return test()


def setUpModule():
    global TMP
    try:
        fake_ros.install()
    except RuntimeError as exc:
        raise unittest.SkipTest(str(exc))
    TMP = Path(tempfile.mkdtemp(prefix="deskbot_ros_"))
    (TMP / "legacy").mkdir()
    shutil.copy(ROOT / "legacy" / "simplified_code.py", TMP / "legacy")
    os.environ["DESKBOT_CORE"] = str(TMP / "legacy" / "simplified_code.py")
    random.seed(4)
    NET.params.update(deskbot_base={"sim": True}, deskbot_assistant={"ai": False}, deskbot_people={"camera": False},
                      deskbot_dashboard={"port": PORT, "https_port": 0, "host": "127.0.0.1"})
    import importlib
    from deskbot_ros.convert import NODES as names
    for name in names:
        if name == "camera":                         # would open this computer's webcam
            continue
        module = importlib.import_module(f"deskbot_ros.nodes.{name}")
        NODES[name] = getattr(module, f"{name.capitalize()}Node")()
        NODES[name].start()
    assert wait_for(lambda: NODES["base"].robot.readings.get("imu"), 10), "the simulated IMU did not start"


def tearDownModule():
    for node in reversed(list(NODES.values())):
        node.stop_all()
        node.destroy_node()
    shutil.rmtree(TMP, ignore_errors=True)


def command(text, node=None, source="user"):
    """Send a command line the way the console does."""
    from deskbot_interfaces.srv import Command
    from deskbot_ros.convert import owner_of
    node = node or owner_of(text) or "navigator"
    kind, callback = NET.services[f"/deskbot/{node}/command"]
    return callback(Command.Request(text=text, source=source), Command.Response())


def base():
    return NODES["base"].robot


def idle():
    return wait_for(lambda: base().move is None and not NODES["navigator"].robot.nav.busy(), 60)


class NodesCase(unittest.TestCase):
    def setUp(self):
        NET.errors.clear()
        command("stop")
        command("map reset")
        self.assertTrue(idle())
        self.assertTrue(wait_for(lambda: NODES["mapping"].epoch == NODES["base"].epoch.n))

    def tearDown(self):
        command("stop")
        self.assertEqual(NET.errors, [], "a callback raised")


class TestHelpers(unittest.TestCase):
    def test_map_survives_the_trip(self):
        from deskbot_ros.convert import grid_to_percent, percent_to_grid
        rows = [[v for v in range(-12, 13)]] * 25
        sent = grid_to_percent(rows, 12)
        self.assertTrue(all(-1 <= v <= 100 for v in sent))
        self.assertEqual(percent_to_grid(sent, 25, 12), rows)

    def test_poses(self):
        from deskbot_ros.convert import compose, inverse
        a, b = (0.3, -0.2, 1.1), (1.0, 0.5, -2.5)
        for got, want in zip(compose(compose(a, b), inverse(b)), a):
            self.assertAlmostEqual(got, want)

    def test_wheel_commands(self):
        from deskbot_ros.convert import wheel_commands
        self.assertEqual(wheel_commands(0.125, 0.0, 0.12, 0.25), (0.5, 0.5))
        left, right = wheel_commands(0.25, 2.0, 0.12, 0.25)         # too fast: scaled, same curve
        self.assertAlmostEqual(right, 1.0)
        self.assertAlmostEqual(left / right, (0.25 - 0.12) / (0.25 + 0.12))

    def test_every_command_word_has_an_owner(self):
        """Each `cmd == "..."` in Robot._execute must be routed, or it would silently run in the wrong node."""
        import inspect
        import re
        from deskbot_ros.convert import WORDS
        from deskbot_ros.core import load_core
        source = inspect.getsource(load_core().Robot._execute)
        words = set(re.findall(r'cmd == "(\w+)"', source))
        for group in re.findall(r"cmd in \(([^)]*)\)", source):
            words |= set(re.findall(r'"([\w\']+)"', group))
        self.assertEqual(words - set(WORDS) - {"map", "sim", "help", "quit"}, set())


class TestBase(NodesCase):
    def test_standard_topics(self):
        for topic in ("/odom", "/imu/data", "/joint_states", "/sonar/front", "/floor/rear", "/touch", "/map",
                      "/deskbot/state"):
            self.assertTrue(wait_for(lambda t=topic: NET.log[t] > 3), topic)
        for link in ("odom->base_link", "map->odom", "base_link->sonar_left"):
            self.assertIn(f"tf {link}", NET.last)

    def test_drive_and_turn_actions(self):
        handle, thread, result = fake_ros.send_goal("/deskbot/move", direction="backward", distance_m=0.10)
        thread.join(15)
        self.assertEqual((handle.status, result[0].message), ("succeeded", "done"))
        self.assertGreater(handle.feedback[-1].travelled_m, 0.03)
        handle, thread, result = fake_ros.send_goal("/deskbot/move", direction="left", angle_deg=60.0)
        thread.join(15)
        self.assertEqual(handle.status, "succeeded")
        self.assertAlmostEqual(math.degrees(base().pose[2]), 60, delta=12)

    def test_action_stop_and_bad_goals(self):
        handle, thread, result = fake_ros.send_goal("/deskbot/move", direction="left", angle_deg=720.0)
        self.assertTrue(wait_for(lambda: len(handle.feedback) > 2))
        command("stop")
        thread.join(5)
        self.assertEqual((handle.status, result[0].success, result[0].message), ("aborted", False, "stopped"))
        handle, thread, result = fake_ros.send_goal("/deskbot/move", direction="left", angle_deg=720.0)
        self.assertTrue(wait_for(lambda: len(handle.feedback) > 2))
        handle.is_cancel_requested = True
        thread.join(5)
        self.assertEqual(handle.status, "canceled")
        self.assertIsNone(base().move)
        self.assertIsNone(fake_ros.send_goal("/deskbot/move", direction="up", seconds=1.0)[0])
        for bad in ({"direction": "forward"}, {"direction": "forward", "angle_deg": 90.0},
                    {"direction": "left", "distance_m": 0.2}, {"direction": "forward", "seconds": math.nan},
                    {"direction": "forward", "seconds": 1.0, "distance_m": 0.2}):
            handle, thread, result = fake_ros.send_goal("/deskbot/move", **bad)
            thread.join(5)
            self.assertEqual(handle.status, "aborted", bad)
            self.assertTrue(result[0].message.startswith("Not moving"), bad)

    def test_cmd_vel_drives_and_times_out(self):
        pub, twist = self.twist()
        twist.linear.x, twist.angular.z = -0.1, 0.5
        for _ in range(10):
            pub.publish(twist)
            time.sleep(0.05)
        left, right = base().applied
        self.assertLess(left, right)                                # backwards and turning left
        self.assertLess(left, 0)
        self.assertTrue(wait_for(lambda: base().move is None, 1.0), "no new /cmd_vel must stop the robot")
        self.assertTrue(wait_for(lambda: base().applied == (0.0, 0.0), 0.5))

    def test_cmd_vel_obeys_the_safety_rules(self):
        pub, twist = self.twist()
        twist.linear.x = 0.2
        end = time.monotonic() + 8
        while time.monotonic() < end and not base().blocked:        # the book is 35 cm ahead
            pub.publish(twist)
            time.sleep(0.05)
        self.assertIn("obstacle", base().blocked)
        for _ in range(6):                                          # insisting does not help
            pub.publish(twist)
            time.sleep(0.05)
        self.assertEqual(base().applied, (0.0, 0.0))
        self.assertGreater(base().readings["sonar"]["front"], 0.15)

    def test_zero_cmd_vel_leaves_other_moves_alone(self):
        pub, twist = self.twist()
        command("left 180deg")
        pub.publish(twist)
        time.sleep(0.2)
        self.assertIsNotNone(base().move)

    def test_state_arrives_before_the_reply_is_used(self):
        """Navigator._do waits 0.1 s and then looks at robot.move: the proxy must already know about the move."""
        nav = NODES["navigator"].robot
        for _ in range(5):
            nav.execute("turn 90", source="nav")
            self.assertIsNotNone(nav.move)
            nav.stop()
            self.assertIsNone(nav.move)

    def twist(self):
        from geometry_msgs.msg import Twist
        return NODES["navigator"].create_publisher(Twist, "/cmd_vel", 1), Twist()


class TestMapAndTrips(NodesCase):
    def test_go_to_the_cup_and_home(self):
        handle, thread, result = fake_ros.send_goal("/deskbot/go_to", target="cup")
        thread.join(120)
        self.assertEqual(handle.status, "succeeded", result and result[0].message)
        x, y, _ = NODES["navigator"].robot.pose
        self.assertLess(math.hypot(0.30 - x, 0.35 - y), 0.45)
        self.assertIn("cup", command("where is the cup").reply)

    def test_go_home(self):
        """Only from the start itself: plan_path of simplified_code.py finds no path home from anywhere else, in the
        one-file program too (docs/software/ros2.md, "Known limits")."""
        self.assertTrue(command("go home").reply.startswith("Going"))
        self.assertTrue(idle())
        self.assertTrue(NODES["navigator"].robot.nav.info()["result"].startswith("arrived"),
                        NODES["navigator"].robot.nav.info())

    def test_the_map_is_the_same_in_every_node(self):
        command("turn 90")
        self.assertTrue(idle())
        mapping, web = NODES["mapping"].robot, NODES["dashboard"].robot
        self.assertTrue(wait_for(lambda: any("#" in row for row in mapping.map.rows())))
        self.assertTrue(wait_for(lambda: mapping.map.rows() == web.map.rows()))

    def test_only_newer_commands_end_a_trip(self):
        from deskbot_interfaces.msg import UserCommand
        robot = NODES["navigator"].robot
        old = UserCommand(node="mapping", text="objects")
        old.header.stamp = robot.node.get_clock().now().to_msg()
        time.sleep(0.05)
        command("help", "navigator")
        n = robot.user_cmds
        robot.on_user_command(old)
        self.assertEqual(robot.user_cmds, n)
        old.header.stamp = robot.node.get_clock().now().to_msg()
        robot.on_user_command(old)
        self.assertEqual(robot.user_cmds, n + 1)

    def test_stop_ends_a_trip(self):
        command("go to the cup")
        self.assertTrue(wait_for(lambda: base().move is not None, 10))
        command("stop")
        self.assertTrue(wait_for(lambda: not NODES["navigator"].robot.nav.busy(), 3))
        time.sleep(0.5)
        self.assertIsNone(base().move)

    def test_cancelled_trip_stops_the_robot(self):
        handle, thread, result = fake_ros.send_goal("/deskbot/go_to", target="scan")
        self.assertTrue(wait_for(lambda: base().move is not None, 10))
        handle.is_cancel_requested = True
        thread.join(5)
        self.assertEqual(handle.status, "canceled")
        self.assertTrue(wait_for(lambda: base().move is None, 2))
        time.sleep(0.5)
        self.assertIsNone(base().move)

    def test_new_spot_restarts_the_map(self):
        command("back 10cm")
        self.assertTrue(idle())
        mapping = NODES["mapping"].robot
        before = mapping.epoch
        command("sim lift on")
        self.assertTrue(wait_for(lambda: mapping.lift["lifted"], 3))
        self.assertIn("lifted", command("forward 0.5").reply)
        time.sleep(1.2)                                             # up for longer than a short lift
        command("sim lift off")
        self.assertTrue(wait_for(lambda: mapping.epoch > before, 5))
        self.assertAlmostEqual(mapping.pose[0], 0.0, delta=0.01)
        self.assertTrue(wait_for(lambda: len(mapping.map.trail) <= 1, 2))

    def test_slam_correction_reaches_the_other_nodes_and_not_the_odometry(self):
        mapping, nav = NODES["mapping"].robot, NODES["navigator"].robot
        odometry = base().pose
        with mapping.lock:
            x, y, th = mapping.pose
            mapping.pose = (x + 0.05, y - 0.02, th + 0.1)
        self.assertTrue(wait_for(lambda: abs(nav.pose[0] - (x + 0.05)) < 1e-3 and abs(nav.pose[2] - th - 0.1) < 1e-3))
        self.assertEqual(base().pose, odometry)
        command("map reset")
        self.assertTrue(wait_for(lambda: nav.pose == (0.0, 0.0, 0.0)))


class TestFeatures(NodesCase):
    def page(self, path):
        with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=5) as r:
            return r.read()

    def post(self, cmd):
        req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/cmd", json.dumps({"cmd": cmd}).encode())
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())["reply"]

    def test_dashboard_has_everything_the_one_file_program_sends(self):
        """Compare with the status of the original Robot with all its features, key by key."""
        from deskbot_ros.core import load_core
        state = json.loads(self.page("/api/state"))
        source = Path(load_core().__file__).read_text(encoding="utf-8")
        body = source.split("def status(self, max_age=0.0):", 1)[1].split("return core\n", 1)[0]
        import re
        wanted = set(re.findall(r'^\s+"(\w+)": ', body, re.M)) - {"left", "right", "left_s", "up_s", "tilt_deg"}   # nested
        self.assertEqual(wanted - set(state), set())
        for name in ("assistant", "tasks", "focus", "people", "phone", "gestures", "rps", "apis", "ideas", "sounds",
                     "voice", "vision", "slam", "oled", "dance", "nav", "imu"):
            self.assertTrue(state[name], name)
        self.assertEqual(state["mode"], "simulation")
        self.assertIn(b"<html", self.page("/").lower())
        self.assertEqual(len(json.loads(self.page("/api/map"))["rows"]), 80)
        self.assertTrue(wait_for(lambda: NODES["dashboard"].robot.oled.png_bytes()))
        self.assertTrue(self.page("/oled.png").startswith(b"\x89PNG"))

        def notes():
            return [n["feature"] for n in json.loads(self.page("/api/state"))["notes"]]
        self.assertTrue(wait_for(lambda: "camera node" in notes(), 7))             # not running in this test
        self.assertNotIn("base node", notes())

    def test_dashboard_drives(self):
        self.assertIn("Turn left", self.post("left 30deg"))
        self.assertTrue(wait_for(lambda: base().move is not None or abs(base().pose[2]) > 0.1, 2))

    def test_assistant_drives_and_shows_its_reply(self):
        reply = self.post("ask turn left")
        self.assertIn("doing", reply)
        self.assertTrue(wait_for(lambda: base().move is not None, 3), reply)
        self.assertTrue(wait_for(lambda: NODES["oled"].robot.oled.say_text in reply, 2))
        command("stop")
        reply = self.post("ask what do you see")
        self.assertIn("Robot:", reply)

    def test_assistant_starts_a_focus_session_in_another_node(self):
        self.post("ask start a focus session for 20 minutes")
        self.assertEqual(NODES["people"].robot.focus.mode, "focus")
        self.assertIn("left of 20 min", command("focus status").reply)
        self.assertIn("stopped", self.post("ask stop the focus session"))
        self.assertEqual(NODES["people"].robot.focus.mode, "idle")

    def test_announcement_reaches_screen_chat_and_speaker(self):
        NODES["people"].robot.announce("Hello from the test", "happy")
        self.assertTrue(wait_for(lambda: NODES["oled"].robot.oled.say_text == "Hello from the test"))
        self.assertTrue(wait_for(lambda: NODES["assistant"].robot.assistant.recent[-1]["speech"]
                                 == "Hello from the test"))
        self.assertTrue(wait_for(lambda: any("Hello from the test" in e for e in base().events)))

    def test_tasks_reach_the_dashboard(self):
        self.assertIn("water the plants", command("todo water the plants").reply)
        self.assertTrue(wait_for(lambda: any("water the plants" in t["title"] for t in
                                             json.loads(self.page("/api/state"))["tasks"]["open"])))

    def test_dance_is_stopped_by_a_person(self):
        self.assertIn("Dancing", command("dance").reply)
        self.assertTrue(wait_for(lambda: base().move is not None, 8))
        self.assertTrue(base().move["label"].startswith("Dance"))
        command("stop")
        self.assertTrue(wait_for(lambda: not NODES["dashboard"].robot.dance.active(), 2))

    def test_commands_are_passed_on(self):
        self.assertIn("sensor", command("help", "navigator").reply.lower())
        self.assertIn("simulation", command("status", "navigator").reply)
        self.assertIn("call /deskbot/people/command", command("focus 10", "base").reply)
        self.assertIn("Unknown command", command("flibber", "navigator").reply)
        self.assertIn("camera node is not running", command("photo", "assistant").reply)


class TestCamera(NodesCase):
    """The camera node on a generated video, with the simulated detections drawn on it."""

    @classmethod
    def setUpClass(cls):
        import cv2
        import numpy as np
        from deskbot_ros.nodes.camera import CameraNode
        path = str(TMP / "video.avi")
        video = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 10, (640, 480))
        for i in range(600):
            img = np.full((480, 640, 3), 40, np.uint8)
            img[:240] = (0, 0, 200)                                 # red above, so "inverted" can be seen
            video.write(img)
        video.release()
        NET.params["deskbot_camera"] = {"source": path}
        cls.node = NODES["camera"] = CameraNode()
        cls.node.start()

    @classmethod
    def tearDownClass(cls):
        NODES.pop("camera").stop_all()
        cls.node.destroy_node()

    def test_video_snapshot_boxes_and_photo(self):
        import cv2
        import numpy as np
        web = NODES["dashboard"].robot.camera
        self.assertTrue(wait_for(lambda: web.frame is not None and web.status.endswith("video.avi"), 8))

        def snapshot():
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/snapshot.jpg", timeout=5) as r:
                return cv2.imdecode(np.frombuffer(r.read(), np.uint8), cv2.IMREAD_COLOR)
        img = snapshot()
        self.assertEqual(img.shape, (480, 640, 3))
        self.assertGreater(img[470, 5, 2], 150)                     # upside down: red is at the bottom
        self.assertTrue(wait_for(lambda: NODES["dashboard"].robot.detector.current()))

        def yellow():                                               # the box colour (0, 200, 255)
            p = snapshot().astype(int)
            return int(((p[..., 0] < 60) & (p[..., 1] > 150) & (p[..., 2] > 200)).sum()) > 50
        self.assertTrue(wait_for(yellow))
        reply = command("photo").reply
        self.assertIn("Photo saved", reply)
        self.assertEqual(len(list((TMP / "legacy" / "photos").glob("*.jpg"))), 1)


class TestZBaseGone(unittest.TestCase):
    """Last (alphabetical order): takes the base node away, then starts a new one."""

    def test_other_nodes_notice_and_recover(self):
        node, nav = NODES.pop("base"), NODES["navigator"].robot
        nav.execute("turn 360", source="nav")
        node.stop_all()
        node.destroy_node()
        self.assertTrue(wait_for(lambda: not nav.online(), 3))
        self.assertIsNone(nav.move)
        self.assertEqual(nav.readings["sonar"], {})
        self.assertTrue(nav.start("forward", 1.0, "Forward").startswith("Not moving"))
        self.assertTrue(nav.execute("forward 1", source="nav").startswith("Not moving"))
        self.assertEqual(node.robot.hw.motors, (0, 0))
        old = NODES["mapping"].epoch
        NODES["base"] = type(node)()
        NODES["base"].start()
        self.assertTrue(wait_for(nav.online, 5))
        self.assertTrue(wait_for(lambda: NODES["mapping"].epoch != old, 3), "a restarted base means a fresh map")
        self.assertTrue(wait_for(lambda: not command("turn 30").reply.startswith("Not moving"), 5))
        self.assertTrue(wait_for(lambda: nav.move is not None, 1))


if __name__ == "__main__":
    unittest.main()
