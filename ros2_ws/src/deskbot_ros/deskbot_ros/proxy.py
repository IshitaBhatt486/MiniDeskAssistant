"""RobotProxy: the Robot of simplified_code.py as seen from another process.

Every feature there (Navigator, People, Assistant, Oled, ...) works on a `robot` object. Here that object is filled
from the topics, its commands go to the node that owns them, and a feature that runs in another node is replaced by
a small stand-in. So the feature classes run unchanged.
"""

import math
import threading
import time
from types import SimpleNamespace

from deskbot_interfaces.msg import Announcement, Display
from deskbot_interfaces.srv import StartMove
from std_msgs.msg import String

from .convert import compose, inverse, owner_of
from .core import load_core

core = load_core()
STILL = (0.0, 0.0, 0.0)
COLLECT_NOTES = core.collect_notes         # the dashboard node replaces the one in the module

# feature in Robot.status() -> (the node that has it, its name there)
STATUS = {"assistant": "assistant", "tasks": "assistant", "apis": "assistant", "ideas": "assistant",
          "accounts": "assistant", "nav": "navigator", "focus": "people", "people": "people", "phone": "phone",
          "gestures": "dashboard", "rps": "dashboard", "sounds": "dashboard", "voice": "dashboard",
          "vision": "detector", "slam": "mapping"}


class RobotProxy(core.Robot):
    def __init__(self, node):                        # not super().__init__: that one starts the motor loop
        self.node = node
        self.local = {}                              # the features that run in this node
        self.lock = threading.RLock()
        self._stop = threading.Event()
        self._status_cache = (0.0, None)
        self._state = None                           # the newest RobotState
        self._heard = -1e9
        self._correction, self._correction_epoch = STILL, 0      # odometry -> map, from SLAM
        self.user_cmds, self.last_user_cmd = 0, -1e9
        self._own_command_ns = 0                     # when this node last ran a person's command
        self._obj_runs, self._turned_at = -1, -1e9   # used by Robot._update_objects
        self.hw = HwProxy(self)
        self.imu = None
        self.map, self.objects = core.ObstacleMap(), RemoteObjects(self)
        self.detector, self.nav = RemoteDetector(self), RemoteNav(self)
        self.oled, self.sounds = RemoteOled(self), RemoteSounds(self)
        self.assistant, self.focus = RemoteAssistant(self), RemoteFocus(self)
        self.phone, self.rps = RemotePhone(self), RemoteRps(self)
        self.dance, self.ideas = RemoteDance(self), RemoteIdeas()
        self.camera = self.people = self.tasks = self.gestures = self.apis = self.voice = self.slam = None

    def add(self, name, feature):
        """Put a feature that runs in this node in place of its stand-in."""
        if feature is not None:
            setattr(self, name, feature)
            self.local[name] = feature
        return feature

    # ----- from the topics -----
    def on_state(self, msg):
        with self.lock:
            self._state, self._heard = msg, time.monotonic()
        self.node.mark_seen("base_state", msg.seq)

    def on_user_command(self, msg):
        stamp = msg.header.stamp
        late = stamp.sec * 10 ** 9 + stamp.nanosec < self._own_command_ns      # given before ours, arrived after it
        if msg.node != self.node.SHORT and not late:              # our own were counted when they ran
            self.user_cmds += 1
            self.last_user_cmd = time.monotonic()

    def set_correction(self, correction, epoch):
        with self.lock:
            self._correction, self._correction_epoch = tuple(correction), epoch

    def online(self):
        return self._state is not None and time.monotonic() - self._heard <= 1.0

    # ----- what the features read -----
    @property
    def epoch(self):
        return self._state.pose_epoch if self._state is not None else 0

    @property
    def odom_pose(self):
        s = self._state
        return (s.x, s.y, s.theta) if s is not None else STILL

    @property
    def correction(self):
        return self._correction if self._correction_epoch == self.epoch else STILL   # an old one: the pose restarted

    @property
    def pose(self):
        with self.lock:
            return compose(self.correction, self.odom_pose)

    @pose.setter
    def pose(self, new):                             # SLAM moves the robot on the map: keep the difference
        with self.lock:
            self.set_correction(compose(new, inverse(self.odom_pose)), self.epoch)

    @property
    def move(self):
        s = self._state
        if not self.online() or not s.moving:
            return None
        return {"dir": s.move_direction, "label": s.move_label, "t0": s.move_id,
                "until": self._heard + s.move_left_s}

    @property
    def blocked(self):
        return self._state.blocked if self.online() else "the base node is not answering"

    @property
    def readings(self):
        s = self._state
        if not self.online():
            return {"sonar": {}, "floor": {}, "imu": None}
        metres = {n: getattr(s, f"sonar_{n}") for n in core.SONARS}
        floor = {"front": s.floor_front, "rear": s.floor_rear}
        return {"sonar": {n: None if math.isnan(d) else d for n, d in metres.items()},
                "floor": {n: None if v < 0 else bool(v) for n, v in floor.items()},
                "imu": {"yaw": s.imu_yaw, "rate": s.imu_rate, "tilt": s.imu_tilt, "still": s.imu_still}
                if s.imu_ok else None}

    @property
    def speed(self):
        return self._state.speed if self._state is not None else 0.0

    @property
    def cal(self):
        s = self._state
        return {"mode": s.calibrating} if s is not None and s.calibrating else None

    @property
    def base(self):
        """The slower part of the base node's status (kept when the base node goes away)."""
        return self.node.others.get("base", {}).get("status") or {}

    @property
    def lift(self):
        s = self._state
        out = dict(self.base.get("lift") or {"enabled": True, "resets": 0, "last": "", "since": None, "up_s": None})
        out.update(lifted=s.lifted, reason=s.lift_reason, lifts=s.lifts) if s else out.update(
            lifted=False, reason="", lifts=0)
        return out

    @property
    def touch(self):
        s = self._state
        out = dict(self.base.get("touch") or {"touched": None, "presses": 0, "last": ""})
        out.update(pats=s.pats if s else 0, holds=s.holds if s else 0)
        return out

    @property
    def cal_message(self):
        return (self.base.get("calibration") or {}).get("last") or ""

    def status(self, max_age=0.0):
        t, cached = self._status_cache
        now = time.monotonic()
        if max_age and cached is not None and now - t < max_age:
            return cached
        r, mv, (x, y, th) = self.readings, self.move, self.pose
        out = dict(self.base)
        if not self.online():
            out["mode"] = "offline"
        out.update(sonar=r["sonar"], floor=r["floor"], pose={"x": x, "y": y, "theta": th}, speed=self.speed,
                   blocked=self.blocked, lift=self.lift, touch=self.touch,
                   move=mv and {"label": mv["label"], "dir": mv["dir"], "left_s": max(0.0, mv["until"] - now)})
        own = self.node.features() if self.local else {}
        for name, node in STATUS.items():
            out[name] = own.get(name) if node == self.node.SHORT else self.node.feature(node, name)
        out["vision"] = self.detector.info() if out["vision"] else None
        out["nav"] = out["nav"] or dict(RemoteNav.IDLE)
        out["accounts"] = out["accounts"] or []
        self._status_cache = (now, out)
        return out

    # ----- what the features do -----
    def event(self, msg):
        self.node.get_logger().info(msg)
        self.node.pub_event.publish(String(data=str(msg)))

    def _execute(self, text, source="user"):
        if source == "user" and text.split()[:1] and text.split()[0].lower() not in ("gesture", "gestures"):
            self._own_command_ns = self.node.tell_user_command(text)     # (a gesture's action counts itself)
        return super()._execute(text, source)

    def execute(self, text, source="user"):
        node = owner_of(text)
        if node is None or node == self.node.SHORT:
            return super().execute(text, source)
        if source == "assistant" and text.strip().lower() == "stop" and self.dance.active():
            self.dance.stop()
        return self.node.send_command(node, text, source)

    def start(self, direction, seconds, label, turn_deg=None, dist_m=None):
        answer = self.node.call(self.node.move_client, StartMove.Request(
            direction=direction, seconds=float(seconds or 0.0), label=label, angle_deg=float(turn_deg or 0.0),
            distance_m=float(dist_m or 0.0)), 3.0)
        if answer is None:
            return "Not moving: the base node is not running or did not answer"
        self.node.wait_seen("base_state", answer.state_seq)
        return answer.reply

    def stop(self):
        return self.node.send_command("base", "stop", "internal")

    def close(self):
        self._stop.set()


# ----- stand-ins for what runs in another node -----
class HwProxy:
    def __init__(self, robot):
        self.robot = robot

    @property
    def mode(self):
        s = self.robot._state
        return s.mode if s is not None else "offline"

    @property
    def reversed(self):
        return (self.robot.node.others.get("base", {}).get("hw") or {}).get("reversed") or {}


class Remote:
    NODE = FEATURE = ""

    def __init__(self, robot):
        self.robot = robot

    def data(self):
        return self.robot.node.feature(self.NODE, self.FEATURE) or {}

    def run(self, text, source="internal"):
        return self.robot.node.send_command(self.NODE, text, source)


class RemoteObjects(core.ObjectMap):
    """The landmarks of the mapping node (load() on every message); find() and describe() work on them here."""

    def __init__(self, robot):
        super().__init__()
        self.robot = robot

    def load(self, items):
        now = time.monotonic()
        with self.lock:
            self.objects = {o["id"]: dict(o, t_seen=now - o["seen_age"], t_update=now - o["update_age"])
                            for o in items}

    def dump(self):
        now = time.monotonic()
        with self.lock:
            return [{k: v for k, v in o.items() if k not in ("t_seen", "t_update")}
                    | {"seen_age": now - o["t_seen"], "update_age": now - o["t_update"]} for o in self.objects.values()]


class RemoteDetector(Remote):
    """Looks like Detector: detections from /deskbot/detections, the rest from the detector node's state."""
    NODE, FEATURE = "detector", "vision"

    def __init__(self, robot):
        super().__init__(robot)
        self.detections, self.det_time, self.frame_size, self.runs = [], -1e9, None, 0

    def on_detections(self, msg):
        node = self.robot.node
        stamp = msg.header.stamp
        age = node.get_clock().now().nanoseconds * 1e-9 - (stamp.sec + stamp.nanosec * 1e-9)
        self.detections = [{"label": d.label, "score": d.score, "box": [d.x1, d.y1, d.x2, d.y2],
                            "bearing_deg": d.bearing_deg, "size": d.size} for d in msg.detections]
        self.frame_size = (msg.image_width, msg.image_height)
        self.det_time, self.runs = time.monotonic() - max(0.0, age), int(msg.run)

    @property
    def enabled(self):
        return bool(self.data().get("enabled"))

    @property
    def model(self):
        return self.data().get("model")

    @property
    def status(self):
        return self.data().get("status") or "the detector node is not running"

    def current(self):
        fresh = time.monotonic() - self.det_time <= core.DETECT_STALE_S
        return list(self.detections) if fresh and self.enabled else []

    def info(self):
        return dict(self.data(), detections=self.current())


class RemoteNav(Remote):
    NODE, FEATURE = "navigator", "nav"
    IDLE = {"active": False, "target": None, "step": "", "result": "", "x": None, "y": None, "path": [],
            "plan_ms": None}

    def __init__(self, robot):
        super().__init__(robot)
        self.state = dict(self.IDLE)                 # Dance.start clears "active" here; _run_id does the real work

    def info(self):
        return self.data() or dict(self.IDLE)

    def busy(self):
        return bool(self.data().get("active"))

    @property
    def _run_id(self):
        return 0

    @_run_id.setter
    def _run_id(self, _):                            # Dance.start bumps it: a dance replaces a trip
        if self.busy():
            self.run("nav cancel")


class RemoteOled(Remote):
    NODE, FEATURE = "oled", "oled"
    device = None

    def __init__(self, robot, port=8080):
        super().__init__(robot)
        self.port = port
        self.png = b""

    def say(self, text, seconds=6.0):
        self.robot.node.pub_display.publish(Display(text=str(text), text_s=float(seconds)))

    def mood(self, face, seconds=4.0):
        self.robot.node.pub_display.publish(Display(mood=str(face), mood_s=float(seconds)))

    def on_image(self, msg):
        self.png = bytes(msg.data)

    def png_bytes(self):
        return self.png

    def info(self):
        return self.data() or {"status": "the oled node is not running", "mode": "off", "showing_text": False,
                               "hardware": False}


class RemoteSounds(Remote):
    def play(self, name):
        self.robot.node.pub_sound.publish(String(data=str(name)))
        return f"Sound: {name}"

    def mood(self, mood):
        return self.play(core.MOOD_SFX.get(mood, "notify"))


class RemoteAssistant(Remote):
    NODE, FEATURE = "assistant", "assistant"

    def announce(self, text, mood="happy"):
        self.robot.node.pub_say.publish(Announcement(text=str(text), mood=str(mood)))

    def ask(self, text, source="typed"):
        return self.run(f"{'heard' if source == 'voice' else 'ask'} {text}", "user")

    def transcribe(self, audio, ctype):              # speech to text needs only the Groq key, not the assistant
        return core.Assistant.transcribe(self, audio, ctype)


class RemoteFocus(Remote):
    NODE, FEATURE = "people", "focus"

    @property
    def mode(self):
        return self.data().get("mode", "idle")

    def info(self):
        return self.data()

    def line(self):
        return self.run("focus status")

    def start(self, minutes=core.FOCUS_DEFAULT_MIN):
        return self.run(f"focus {minutes}")

    def stop(self):
        return self.run("focus stop")


class RemotePhone(Remote):
    NODE, FEATURE = "phone", "phone"

    @property
    def state(self):
        return self.data().get("state", "unknown")

    def info(self):
        return self.data() or {"phone": "", "state": "unknown"}


class RemoteRps(Remote):
    NODE, FEATURE = "dashboard", "rps"

    def waiting(self):
        return self.data().get("state") == "waiting"

    def start(self):
        return self.run("rps")

    def play(self, move, source="typed"):
        return self.run(f"rps {move}")

    def stop(self):
        return self.run("rps stop")


class RemoteDance(Remote):
    NODE, FEATURE = "dashboard", "dance"

    def active(self):
        return bool(self.data().get("active"))

    def stop(self):
        return self.run("dance stop")


class RemoteIdeas:
    """The notebook is a file: read it when asked (the dashboard's download)."""

    def markdown(self):
        return core.Ideas().markdown()


class Desk(SimpleNamespace):
    """The simulated desk for SimDetector: where things really are, from the base node."""
    BOXES = core.SimHardware.BOXES
    _ray = core.SimHardware._ray
