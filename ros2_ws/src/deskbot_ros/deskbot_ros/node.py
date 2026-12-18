"""DeskbotNode: what every node of the robot shares - the topics, the command service and the start/stop order."""

import json
import os
import threading
import time
from types import SimpleNamespace

import rclpy
from deskbot_interfaces.msg import Announcement, Display, NodeState, RobotState, UserCommand
from deskbot_interfaces.srv import Command, StartMove
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import ExternalShutdownException, MultiThreadedExecutor
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from .core import load_core
from .proxy import COLLECT_NOTES, RobotProxy

SENSOR_QOS = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
ONLINE_S = 1.0              # no state from the base node for this long: it is gone
FEATURE_FRESH_S = 5.0       # a node silent for this long is gone (its features show as off)
CALL_TIMEOUT_S = {"base": 3.0, "assistant": 90.0}        # the assistant may try two AI services
THREADS = 8                 # callbacks that may run (or wait for another node) at the same time


class DeskbotNode(Node):
    """Subclasses set SHORT and override setup() (make the features), features() and shutdown()."""

    SHORT = "node"
    STATE_PERIOD_S = 0.5    # how often this node's NodeState goes out
    NEEDS_BASE = True       # wait for the base node before setup()

    def __init__(self):
        super().__init__(f"deskbot_{self.SHORT}")
        self.core = load_core()
        self.core.log = lambda msg: self.get_logger().info(str(msg).strip())
        self.core.install_crash_guards()
        self.group = ReentrantCallbackGroup()
        self.stopping = threading.Event()
        self.heard = threading.Condition()           # notified when a state message of any node arrives
        self.seen = {}                               # node -> (last state_seq, when)
        self.others = {}                             # node -> its features (from NodeState)
        self.state_seq = 0
        self._publish_lock = threading.Lock()
        self._command_clients = {}
        self._parts = []                             # features with a close(), closed in reverse order
        self.pub_nodes = self.create_publisher(NodeState, "/deskbot/nodes", 20)
        self.pub_user = self.create_publisher(UserCommand, "/deskbot/user_command", 10)
        self.pub_event = self.create_publisher(String, "/deskbot/event", 20)
        self.pub_sound = self.create_publisher(String, "/deskbot/sound", 10)
        self.pub_display = self.create_publisher(Display, "/deskbot/display", 10)
        self.pub_say = self.create_publisher(Announcement, "/deskbot/say", 10)
        self.robot = self.make_robot()
        self.listen(NodeState, "/deskbot/nodes", self._on_node_state, 20)

    # ----- for subclasses -----
    def make_robot(self):
        robot = RobotProxy(self)
        self.move_client = self.create_client(StartMove, "/deskbot/base/start_move", callback_group=self.group)
        self.listen(RobotState, "/deskbot/state", robot.on_state, 10)
        self.listen(UserCommand, "/deskbot/user_command", robot.on_user_command, 10)
        return robot

    def setup(self):
        pass

    def features(self):
        """{feature: JSON data} for the dashboard and the other nodes."""
        return {}

    def shutdown(self):
        pass

    # ----- small helpers -----
    def opt(self, name, default):
        return self.declare_parameter(name, default).value

    def listen(self, kind, topic, callback, qos=10):
        """Each subscription has its own group: its messages arrive in order, whatever the others do."""
        return self.create_subscription(kind, topic, callback, qos,
                                        callback_group=MutuallyExclusiveCallbackGroup())

    def every(self, seconds, callback):
        """A timer whose callback never runs twice at the same time (a slow run skips a beat)."""
        busy = threading.Lock()

        def run():
            if not busy.acquire(blocking=False):
                return
            try:
                if not self.stopping.is_set():
                    callback()
            finally:
                busy.release()
        return self.create_timer(seconds, run, callback_group=self.group)

    def part(self, feature, factory, *args, **kwargs):
        """Start one feature. If it fails it is noted on the dashboard and the node runs on without it."""
        obj = self.core.guarded(feature, factory, *args, **kwargs)
        if obj is not None and hasattr(obj, "close"):
            self._parts.append(obj)
        return obj

    def tell_user_command(self, text):
        """Tell the other nodes that a person gave a command. Returns its time in ns."""
        now, msg = self.get_clock().now(), UserCommand(node=self.SHORT, text=text)
        msg.header.stamp = now.to_msg()
        self.pub_user.publish(msg)
        return now.nanoseconds

    # ----- state of the nodes -----
    def _on_node_state(self, msg):
        if msg.node == self.SHORT:
            return
        try:
            data = json.loads(msg.json)
        except ValueError:
            return
        self.others[msg.node] = data
        self.on_features(msg.node, data)
        self.mark_seen(msg.node, msg.seq)

    def on_features(self, node, data):
        """Called with every state message of another node."""

    def mark_seen(self, node, seq):
        with self.heard:
            self.seen[node] = (int(seq), time.monotonic())
            self.heard.notify_all()

    def alive(self, node, within=FEATURE_FRESH_S):
        return time.monotonic() - self.seen.get(node, (0, -1e9))[1] <= within

    def feature(self, node, name):
        """The last known data of another node's feature, or None when that node is gone."""
        return self.others.get(node, {}).get(name) if self.alive(node) else None

    def wait_seen(self, node, seq, timeout=0.5):
        """Wait until this node has the state that includes a command's effect (a reply can overtake the topic)."""
        with self.heard:
            return self.heard.wait_for(lambda: self.seen.get(node, (-1, 0))[0] >= seq, timeout)

    def notes(self):
        """This node's problems, for the dashboard's Notes card."""
        r, mode = self.robot, SimpleNamespace(mode=self.robot.hw.mode)
        own = r.local
        view = SimpleNamespace(hw=mode, detector=own.get("detector"), oled=own.get("oled"), imu=None, filter=None,
                               apis=own.get("apis"), phone=own.get("phone"), assistant=own.get("assistant"))
        return COLLECT_NOTES(view, own.get("camera"))

    def publish_node_state(self):
        with self._publish_lock:
            self.state_seq += 1
            data = dict(self.features(), notes=self.notes())
            self.pub_nodes.publish(NodeState(node=self.SHORT, seq=self.state_seq, json=json.dumps(data, default=str)))
            return self.state_seq

    # ----- commands -----
    def _on_command(self, request, response):
        response.node = self.SHORT
        response.reply = self.run_command(request.text, request.source or "user")
        response.state_seq = self.publish_node_state()
        return response

    def run_command(self, text, source):
        reply = self.robot.execute(text, source)
        return "Stop the robot with Ctrl+C in the terminal of 'ros2 launch'" if reply == "quit" else str(reply)

    def call(self, client, request, timeout):
        """Call a service from any thread. The response, or None (not running / no answer in time)."""
        if not client.service_is_ready() and not client.wait_for_service(timeout_sec=1.0):
            return None
        done = threading.Event()
        future = client.call_async(request)
        future.add_done_callback(lambda _: done.set())
        if not done.wait(timeout):
            client.remove_pending_request(future)
            return None
        return future.result()

    def send_command(self, node, text, source):
        if node not in self._command_clients:
            self._command_clients[node] = self.create_client(Command, f"/deskbot/{node}/command",
                                                             callback_group=self.group)
        answer = self.call(self._command_clients[node], Command.Request(text=text, source=source),
                           CALL_TIMEOUT_S.get(node, 5.0))
        if answer is None:
            why = f"the {node} node is not running or did not answer"
            return f"Not moving: {why}" if node == "base" else f"Sorry, {why}"
        self.wait_seen("base_state" if node == "base" else node, answer.state_seq)
        return answer.reply

    # ----- life -----
    def start(self):
        """Called once while the executor already runs."""
        if self.NEEDS_BASE:
            waiting = False
            while not (self.alive("base") and "base" in self.others and self.robot.online()):
                if not waiting:
                    waiting = True
                    self.get_logger().info("waiting for the base node")
                with self.heard:
                    self.heard.wait(0.5)
                if self.stopping.is_set():
                    return
        self.setup()
        self.create_service(Command, f"/deskbot/{self.SHORT}/command", self._on_command, callback_group=self.group)
        self.every(self.STATE_PERIOD_S, self.publish_node_state)
        self.get_logger().info("ready")

    def stop_all(self):
        self.stopping.set()
        self.robot._stop.set()
        for obj in reversed(self._parts):
            try:
                obj.close()
            except Exception as exc:
                print(f"[{self.SHORT}] closing {type(obj).__name__}: {exc}", flush=True)
        self.shutdown()


def run(node_class, background=True, args=None):
    """main() of every node. background: run below the base node's priority, so the motor loop gets the CPU first."""
    rclpy.init(args=args)
    if background and hasattr(os, "nice"):
        os.nice(10)
    node, executor = None, MultiThreadedExecutor(num_threads=THREADS)
    try:
        node = node_class()
        executor.add_node(node)
        failed = []

        def start():
            try:
                node.start()
            except Exception as exc:
                failed.append(exc)
                node.get_logger().error(f"could not start: {type(exc).__name__}: {exc}")
                node.stopping.set()
        threading.Thread(target=start, daemon=True, name="start").start()
        while rclpy.ok() and not node.stopping.is_set():
            executor.spin_once(timeout_sec=0.2)
        if failed:
            raise SystemExit(1)                      # the launch file starts it again
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        if node is not None:
            node.stop_all()
        executor.shutdown(timeout_sec=1.0)
        if node is not None:
            node.destroy_node()
        rclpy.try_shutdown()
