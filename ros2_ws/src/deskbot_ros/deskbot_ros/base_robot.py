"""BaseRobot: the real Robot of simplified_code.py, plus /cmd_vel driving. No ROS here."""

import math
import time

from .convert import wheel_commands
from .core import load_core

core = load_core()
CMD_VEL_TIMEOUT_S = 0.5     # no new /cmd_vel for this long: stop
CMD_VEL_MIN = 0.01          # m/s or rad/s: less is zero


class NoMap(core.ObstacleMap):
    """The map is made by the mapping node, so the motor loop does not spend time on one."""

    def update(self, pose, sonar, floor=None):
        pass


class PoseEpoch:
    """Sits where Robot keeps its SLAM: Robot calls reset() each time AFTER it put the pose back to (0, 0)."""

    def __init__(self):
        self.n = int(time.time()) % 2 ** 31          # not 0: a restarted base node must look like a new pose too

    def reset(self):
        self.n += 1

    def info(self):
        return None


class BaseRobot(core.Robot):
    def __init__(self, hw, check_edges=True, on_user_command=lambda text: None):
        self.on_user_command = on_user_command       # set first: super().__init__ starts the motor loop
        self.stops = self.moves = 0
        super().__init__(hw, check_edges=check_edges)
        self.map, self.slam = NoMap(), PoseEpoch()

    def _execute(self, text, source="user"):
        if source == "user" and text.strip():
            self.on_user_command(text)
        return super()._execute(text, source)

    def start(self, *args, **kwargs):
        with self.lock:
            before = self.move
            reply = super().start(*args, **kwargs)
            self.moves += self.move is not before
        return reply

    def stop(self):
        self.stops += 1
        return super().stop()

    # ----- /cmd_vel: a move with its own wheel speeds, kept alive by every new message -----
    def drive_velocity(self, v, w):
        """v m/s forward, w rad/s left. Every safety rule of the typed moves applies. '' or why it does not move."""
        if not (math.isfinite(v) and math.isfinite(w)):
            return "not a number"
        with self.lock:
            mv = self.move
            driving = mv is not None and "wheels" in mv
            if abs(v) < CMD_VEL_MIN and abs(w) < CMD_VEL_MIN:
                if driving:                          # zero ends only a /cmd_vel move: joysticks send zeros all the time
                    self.stop()
                return ""
            if self.cal:
                return "encoder calibration in progress"
            turn = "left" if w > 0 else "right"
            way = ("forward" if v > 0 else "backward") if abs(v) >= CMD_VEL_MIN else turn
            curve = way in ("forward", "backward") and abs(w) >= CMD_VEL_MIN
            margin = 0.0 if driving and mv["dir"] == way else core.START_MARGIN
            why = (super().why_unsafe(way, self.readings, margin)
                   or (curve and super().why_unsafe(turn, self.readings, margin)) or "")
            if why:
                self.blocked = why
                if driving:
                    self.stop()
                return why
            now = time.monotonic()
            if not driving:
                self.on_user_command("cmd_vel")
                self.moves += 1
                self.blocked, self.stuck_wheel, self._stuck_since = "", None, [None, None]
            self.move = {"dir": way, "label": "Teleop", "t0": mv["t0"] if driving else now,
                         "until": now + CMD_VEL_TIMEOUT_S, "turn": turn if curve else None,
                         "wheels": wheel_commands(v, w, core.TRACK_WIDTH, core.WHEEL_SPEED_AT_FULL)}
            return ""

    def why_unsafe(self, direction, r, margin=0.0, sonar_optional=False):
        why = super().why_unsafe(direction, r, margin, sonar_optional)
        mv = self.move
        if not why and mv is not None and mv.get("turn") and direction == mv["dir"]:     # a curve also swings sideways
            why = super().why_unsafe(mv["turn"], r, margin, sonar_optional)
        return why

    def _set_motors(self, left, right):
        mv = self.move
        if (left, right) != (0.0, 0.0) and mv is not None and "wheels" in mv:
            left, right = mv["wheels"]
        super()._set_motors(left, right)
