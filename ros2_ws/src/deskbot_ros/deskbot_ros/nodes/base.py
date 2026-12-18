"""base: motors, encoders, sonars, edge sensors, IMU, touch pad. The only node that can move the robot.

The 50 Hz loop that reads the sensors and stops the motors runs inside this process (BaseRobot), so no topic, no
network and no other node sits between a sensor and a stop.
"""

import math
import time

from deskbot_interfaces.action import Move
from deskbot_interfaces.msg import RobotState
from deskbot_interfaces.srv import StartMove
from geometry_msgs.msg import TransformStamped, Twist
from nav_msgs.msg import Odometry
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from sensor_msgs.msg import Imu, JointState, Range
from std_msgs.msg import Bool, String
from tf2_ros import StaticTransformBroadcaster, TransformBroadcaster

from ..base_robot import BaseRobot
from ..convert import owner_of, yaw_quaternion
from ..node import SENSOR_QOS, DeskbotNode, run
from ..proxy import COLLECT_NOTES, RemoteOled

STATE_HZ = 20
WAYS = ("forward", "backward", "left", "right")


def set_yaw(q, th):
    q.x, q.y, q.z, q.w = yaw_quaternion(th)


class BaseNode(DeskbotNode):
    SHORT = "base"
    STATE_PERIOD_S = 0.25
    NEEDS_BASE = False

    def make_robot(self):
        c = self.core
        sim, speed = self.opt("sim", False), float(self.opt("speed", 0.5))
        edges, lift = self.opt("edges", True), self.opt("lift", True)
        hw = c.make_hardware(sim, use_encoders=self.opt("encoders", True), use_imu=self.opt("imu", True),
                             imu_address=int(self.opt("imu_address", "0x68"), 0),
                             touch_pin=c.TOUCH_PIN if self.opt("touch", True) else None)
        robot = BaseRobot(hw, check_edges=edges, on_user_command=self.tell_user_command)
        robot.speed = max(0.1, min(1.0, speed))
        robot.ignore_obstacles = self.opt("ignore_obstacles", False)
        robot.lift["enabled"] = lift
        robot.node, robot.local = self, {}
        self.epoch, self.seq = robot.slam, 0
        return robot

    def setup(self):
        self.robot.oled = RemoteOled(self.robot, int(self.opt("dashboard_port", 8080)))
        self.pub_state = self.create_publisher(RobotState, "/deskbot/state", 10)
        self.pub_odom = self.create_publisher(Odometry, "odom", 10)
        self.pub_imu = self.create_publisher(Imu, "imu/data", SENSOR_QOS)
        self.pub_joints = self.create_publisher(JointState, "joint_states", 10)
        self.pub_touch = self.create_publisher(Bool, "touch", 10)
        self.pub_range = {n: self.create_publisher(Range, f"sonar/{n}", SENSOR_QOS) for n in self.core.SONARS}
        self.pub_floor = {n: self.create_publisher(Bool, f"floor/{n}", 10) for n in ("front", "rear")}
        self.tf, self.static_tf = TransformBroadcaster(self), StaticTransformBroadcaster(self)
        self.static_tf.sendTransform([self.frame("base_link", f"sonar_{n}", (off * math.cos(a), off * math.sin(a), a))
                                      for n, (a, off) in self.core.SONAR_MOUNT.items()])
        self.listen(String, "/deskbot/event", lambda m: self.robot.event(m.data), 20)
        self.listen(Twist, "cmd_vel", self.on_cmd_vel, 1)
        self.create_service(StartMove, "/deskbot/base/start_move", self.on_start_move, callback_group=self.group)
        self.move_server = ActionServer(self, Move, "/deskbot/move", self.run_move, callback_group=self.group,
                                        goal_callback=lambda goal: GoalResponse.ACCEPT if goal.direction in WAYS
                                        else GoalResponse.REJECT,
                                        cancel_callback=lambda _: CancelResponse.ACCEPT)
        self.every(1.0 / STATE_HZ, self.publish_state)

    # ----- publishing -----
    def frame(self, parent, child, pose):
        t = TransformStamped()
        t.header.stamp = self.get_clock().now().to_msg()
        t.header.frame_id, t.child_frame_id = parent, child
        t.transform.translation.x, t.transform.translation.y = float(pose[0]), float(pose[1])
        set_yaw(t.transform.rotation, pose[2])
        return t

    def publish_state(self):
        """RobotState and the standard sensor topics. Also called right after every command."""
        r = self.robot
        with self._publish_lock:
            self.seq += 1
            m = RobotState(seq=self.seq)
            m.header.stamp, m.header.frame_id = self.get_clock().now().to_msg(), "odom"
            with r.lock:                             # one consistent moment of the control loop
                sonar, floor, imu = r.readings["sonar"], r.readings["floor"], r.readings.get("imu")
                mv, counts, applied = r.move, r.enc_counts, r.applied
                m.pose_epoch = self.epoch.n
                m.x, m.y, m.theta = (float(v) for v in r.pose)
                m.mode, m.speed, m.blocked = r.hw.mode, float(r.speed), r.blocked
                m.moving, m.move_id = mv is not None, r.moves
                if mv is not None:
                    m.move_direction, m.move_label = mv["dir"], mv["label"]
                    m.move_left_s = max(0.0, mv["until"] - time.monotonic())
                m.lifted, m.lift_reason, m.lifts = r.lift["lifted"], r.lift["reason"], r.lift["lifts"]
                m.pats, m.holds, touched = r.touch["pats"], r.touch["holds"], r.touch["touched"]
                m.calibrating = r.cal["mode"] if r.cal else ""
            m.edges_checked, m.obstacles_ignored = r.check_edges, r.ignore_obstacles
            for n in self.core.SONARS:
                setattr(m, f"sonar_{n}", math.nan if sonar.get(n) is None else float(sonar[n]))
            for n in ("front", "rear"):
                setattr(m, f"floor_{n}", -1 if floor.get(n) is None else int(bool(floor[n])))
            if imu:
                m.imu_ok, m.imu_still = True, bool(imu["still"])
                m.imu_yaw, m.imu_rate, m.imu_tilt = float(imu["yaw"]), float(imu["rate"]), float(imu["tilt"])
            self.pub_state.publish(m)
            self.publish_standard(m, applied, counts, touched)
            return self.seq

    def publish_standard(self, m, applied, counts, touched):
        c, stamp = self.core, m.header.stamp
        self.tf.sendTransform(self.frame("odom", "base_link", (m.x, m.y, m.theta)))
        odom = Odometry(child_frame_id="base_link")
        odom.header.stamp, odom.header.frame_id = stamp, "odom"
        odom.pose.pose.position.x, odom.pose.pose.position.y = m.x, m.y
        set_yaw(odom.pose.pose.orientation, m.theta)
        left, right = (v * c.WHEEL_SPEED_AT_FULL for v in applied)     # what the motors were told, not measured
        odom.twist.twist.linear.x = float((left + right) / 2)
        odom.twist.twist.angular.z = m.imu_rate if m.imu_ok else float((right - left) / c.TRACK_WIDTH)
        self.pub_odom.publish(odom)
        if m.imu_ok:
            imu = Imu()
            imu.header.stamp, imu.header.frame_id = stamp, "base_link"
            set_yaw(imu.orientation, m.imu_yaw)
            imu.angular_velocity.z = m.imu_rate
            imu.linear_acceleration_covariance[0] = -1.0               # not given
            self.pub_imu.publish(imu)
        for n, pub in self.pub_range.items():
            d = getattr(m, f"sonar_{n}")
            if not math.isnan(d):
                rng = Range(radiation_type=Range.ULTRASOUND, field_of_view=0.26, min_range=0.02,
                            max_range=float(c.SONAR_MAX), range=d if d < c.SONAR_MAX * 0.95 else math.inf)
                rng.header.stamp, rng.header.frame_id = stamp, f"sonar_{n}"
                pub.publish(rng)
        for n, pub in self.pub_floor.items():
            if getattr(m, f"floor_{n}") >= 0:
                pub.publish(Bool(data=getattr(m, f"floor_{n}") == 1))
        if touched is not None:
            self.pub_touch.publish(Bool(data=bool(touched)))
        cal = getattr(self.robot.hw, "calibration", None)
        if counts is not None and cal:
            turns = [2 * math.pi * counts[i] / cal[f"{s}_counts_per_rev"] for i, s in enumerate(("left", "right"))]
            joints = JointState(name=["left_wheel_joint", "right_wheel_joint"], position=turns)
            joints.header.stamp = stamp
            self.pub_joints.publish(joints)

    def features(self):
        r = self.robot
        hw = {"reversed": dict(getattr(r.hw, "reversed", {}) or {})}
        if r.hw.mode == "simulation":
            hw["objects"] = [list(o) for o in r.hw.OBJECTS]
        return {"status": r.status(), "hw": hw}

    def notes(self):
        return COLLECT_NOTES(OwnParts(self.robot), None)

    # ----- commands -----
    def run_command(self, text, source):
        owner = owner_of(text)
        if owner not in (None, "base"):
            return f"That is for the {owner} node: call /deskbot/{owner}/command"
        return super().run_command(text, source)

    def _on_command(self, request, response):
        response = super()._on_command(request, response)
        response.state_seq = self.publish_state()
        return response

    def on_start_move(self, request, response):
        reply = self.start_move(request)
        response.accepted, response.reply = not reply.startswith("Not moving"), reply
        response.state_seq = self.publish_state()
        return response

    def start_move(self, req):
        values = (req.seconds, req.distance_m, req.angle_deg)
        if req.direction not in WAYS or not all(math.isfinite(v) and v >= 0 for v in values):
            return "Not moving: give a direction (forward, backward, left, right) and positive numbers"
        straight = req.direction in ("forward", "backward")
        if (req.distance_m and not straight) or (req.angle_deg and straight) or sum(v > 0 for v in values) != 1:
            return "Not moving: give one of seconds, distance_m (forward/backward), angle_deg (left/right)"
        c = self.core
        if req.distance_m and not c.DRIVE_MIN_M <= req.distance_m <= c.DRIVE_MAX_M:
            return f"Not moving: distance_m must be {c.DRIVE_MIN_M:g} to {c.DRIVE_MAX_M:g}"
        if req.angle_deg and not 1 <= req.angle_deg <= 1080:
            return "Not moving: angle_deg must be 1 to 1080"
        label = getattr(req, "label", "") or req.direction.capitalize()
        return self.robot.start(req.direction, req.seconds, label, req.angle_deg or None, req.distance_m or None)

    def on_cmd_vel(self, msg):
        self.robot.drive_velocity(msg.linear.x, msg.angular.z)

    def run_move(self, goal):
        """The /deskbot/move action: one move, until it ended."""
        r, result = self.robot, Move.Result()
        self.tell_user_command("move action")
        with r.lock:
            before = r.move
            result.message = self.start_move(goal.request)
            mine, stops = r.move, r.stops
        if mine is None or mine is before:
            goal.abort()
            return result
        x0, y0, last = r.pose
        turned = 0.0
        while r.move is mine and not self.stopping.is_set():
            if goal.is_cancel_requested:
                r.stop()
                goal.canceled()
                result.message = "cancelled"
                return result
            x, y, th = r.pose
            turned += math.atan2(math.sin(th - last), math.cos(th - last))
            last = th
            goal.publish_feedback(Move.Feedback(travelled_m=math.hypot(x - x0, y - y0),
                                                turned_deg=math.degrees(turned)))
            time.sleep(0.05)
        why = (r.blocked or ("stopped" if r.stops != stops else "") or
               ("another move took over" if r.move is not None else ""))
        result.success, result.message = not why, why or "done"
        if why:
            goal.abort()
        else:
            goal.succeed()
        return result

    def shutdown(self):
        self.robot.close()                           # motors off, pins released


class OwnParts:
    """The base robot without the parts that live in other nodes, for collect_notes."""
    detector = oled = apis = phone = assistant = None

    def __init__(self, robot):
        self.hw, self.imu, self.filter = robot.hw, robot.imu, robot.filter


def main(args=None):
    run(BaseNode, background=False, args=args)


if __name__ == "__main__":
    main()
