"""A small stand-in for rclpy, so the nodes of ros2_ws run inside one test process on a machine without ROS 2.

The robot's own messages are built from the real .msg/.srv/.action files. Like the classes ROS generates, they refuse
unknown fields and wrong types (an int for a float64 is an error). Not covered: DDS, QoS matching, the executor,
launch files, colcon.
"""

import copy
import math
import queue
import sys
import threading
import time
import types
from array import array
from collections import defaultdict
from pathlib import Path

INTERFACES = Path(__file__).resolve().parents[1] / "ros2_ws" / "src" / "deskbot_interfaces"
LIMITS = {f"{u}int{b}": ((0, 2 ** b - 1) if u else (-2 ** (b - 1), 2 ** (b - 1) - 1))
          for u in ("", "u") for b in (8, 16, 32, 64)}
TYPES = {}                          # "pkg/Name" -> class

STANDARD = {
    "builtin_interfaces/Time": "int32 sec\nuint32 nanosec",
    "std_msgs/Header": "builtin_interfaces/Time stamp\nstring frame_id",
    "std_msgs/String": "string data", "std_msgs/Bool": "bool data",
    "geometry_msgs/Vector3": "float64 x\nfloat64 y\nfloat64 z", "geometry_msgs/Point": "float64 x\nfloat64 y\nfloat64 z",
    "geometry_msgs/Quaternion": "float64 x\nfloat64 y\nfloat64 z\nfloat64 w",
    "geometry_msgs/Twist": "geometry_msgs/Vector3 linear\ngeometry_msgs/Vector3 angular",
    "geometry_msgs/Transform": "geometry_msgs/Vector3 translation\ngeometry_msgs/Quaternion rotation",
    "geometry_msgs/TransformStamped": "std_msgs/Header header\nstring child_frame_id\ngeometry_msgs/Transform transform",
    "geometry_msgs/Pose": "geometry_msgs/Point position\ngeometry_msgs/Quaternion orientation",
    "geometry_msgs/PoseStamped": "std_msgs/Header header\ngeometry_msgs/Pose pose",
    "geometry_msgs/PoseWithCovariance": "geometry_msgs/Pose pose\nfloat64[36] covariance",
    "geometry_msgs/TwistWithCovariance": "geometry_msgs/Twist twist\nfloat64[36] covariance",
    "nav_msgs/Odometry": "std_msgs/Header header\nstring child_frame_id\ngeometry_msgs/PoseWithCovariance pose\n"
                         "geometry_msgs/TwistWithCovariance twist",
    "nav_msgs/MapMetaData": "builtin_interfaces/Time map_load_time\nfloat32 resolution\nuint32 width\nuint32 height\n"
                            "geometry_msgs/Pose origin",
    "nav_msgs/OccupancyGrid": "std_msgs/Header header\nnav_msgs/MapMetaData info\nint8[] data",
    "nav_msgs/Path": "std_msgs/Header header\ngeometry_msgs/PoseStamped[] poses",
    "sensor_msgs/CompressedImage": "std_msgs/Header header\nstring format\nuint8[] data",
    "sensor_msgs/Imu": "std_msgs/Header header\ngeometry_msgs/Quaternion orientation\nfloat64[9] orientation_covariance\n"
                       "geometry_msgs/Vector3 angular_velocity\nfloat64[9] angular_velocity_covariance\n"
                       "geometry_msgs/Vector3 linear_acceleration\nfloat64[9] linear_acceleration_covariance",
    "sensor_msgs/JointState": "std_msgs/Header header\nstring[] name\nfloat64[] position\nfloat64[] velocity\n"
                              "float64[] effort",
    "sensor_msgs/Range": "std_msgs/Header header\nuint8 radiation_type\nfloat32 field_of_view\nfloat32 min_range\n"
                         "float32 max_range\nfloat32 range",
}


def _check(kind, value, where):
    if kind == "bool":
        ok = isinstance(value, bool)
    elif kind in ("float32", "float64"):
        ok = isinstance(value, float)
    elif kind in LIMITS:
        ok = isinstance(value, int) and LIMITS[kind][0] <= value <= LIMITS[kind][1]
    elif kind == "string":
        ok = isinstance(value, str)
    else:
        ok = isinstance(value, TYPES[kind])
    assert ok, f"{where} must be {kind}, got {type(value).__name__} {value!r}"


def _default(kind):
    if kind == "bool":
        return False
    if kind.startswith("float"):
        return 0.0
    return 0 if kind in LIMITS else "" if kind == "string" else TYPES[kind]()


def make_type(name, text):
    fields = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0].split()
        if line:
            kind, _, size = line[0].partition("[")
            fields[line[1]] = (kind, None if not size else size.rstrip("]") or "any")

    class Message:
        __slots__ = tuple(f"_{f}" for f in fields)

        def __init__(self, **kwargs):
            for f, (kind, size) in fields.items():
                value = _default(kind) if size is None else [_default(kind) for _ in range(int(size))] \
                    if size != "any" else []
                object.__setattr__(self, f"_{f}", value)
            for f, v in kwargs.items():
                setattr(self, f, v)

        def __getattr__(self, f):
            if f.startswith("_"):
                raise AttributeError(f)
            return object.__getattribute__(self, f"_{f}")

        def __setattr__(self, f, value):
            if f not in fields:
                raise AttributeError(f"{name} has no field {f!r}")
            kind, size = fields[f]
            where = f"{name}.{f}"
            if size is None:
                _check(kind, value, where)
            elif not isinstance(value, array):
                assert isinstance(value, (list, tuple, bytes)), f"{where} must be a sequence"
                assert size == "any" or len(value) == int(size), f"{where} must have {size} items"
                for v in value[:500]:
                    _check(kind, v, where)
            object.__setattr__(self, f"_{f}", value)

        def validate(self):                                  # lists changed in place are checked when sent
            for f, (kind, size) in fields.items():
                v = getattr(self, f)
                if size is not None:
                    setattr(self, f, v)
                for item in ([v] if size is None else [] if isinstance(v, array) else v):
                    if hasattr(item, "validate"):
                        item.validate()

        def __deepcopy__(self, memo):
            new = type(self)()
            for f in fields:
                object.__setattr__(new, f"_{f}", copy.deepcopy(getattr(self, f), memo))
            return new

    Message.__name__ = name.split("/")[-1]
    TYPES[name] = Message
    return Message


# ----- the "network" -----
class Net:
    def __init__(self):
        self.lock = threading.Lock()
        self.subs, self.services, self.actions = defaultdict(list), {}, {}
        self.log = defaultdict(int)                          # topic -> messages sent
        self.last = {}
        self.params = {}                                     # node name -> {parameter: value}
        self.errors = []
        self.down = False


NET = Net()


def _guard(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        import traceback
        NET.errors.append(traceback.format_exc())
        raise exc


class Publisher:
    def __init__(self, kind, topic):
        self.kind, self.topic = kind, topic

    def publish(self, msg):
        assert isinstance(msg, self.kind), f"{self.topic}: {type(msg).__name__} is not {self.kind.__name__}"
        msg.validate()
        with NET.lock:
            NET.log[self.topic] += 1
            NET.last[self.topic] = msg
            subs = list(NET.subs[self.topic])
        for sub in subs:
            assert sub.kind is self.kind, f"{self.topic}: subscriber wants {sub.kind.__name__}"
            sub.inbox.put(copy.deepcopy(msg))

    def get_subscription_count(self):
        return len(NET.subs[self.topic])


class Subscription:
    def __init__(self, node, kind, topic, callback):
        self.kind, self.topic, self.callback, self.inbox, self.node = kind, topic, callback, queue.Queue(), node
        with NET.lock:
            NET.subs[topic].append(self)
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while not self.node.dead:
            try:
                msg = self.inbox.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                _guard(self.callback, msg)
            except Exception:
                pass


class Future:
    def __init__(self):
        self._done, self._value, self._callbacks = False, None, []

    def add_done_callback(self, fn):
        self._callbacks.append(fn)
        if self._done:
            fn(self)

    def set(self, value):
        self._value, self._done = value, True
        for fn in self._callbacks:
            fn(self)

    def result(self):
        return self._value


class Client:
    def __init__(self, kind, name):
        self.kind, self.name = kind, name

    def service_is_ready(self):
        return self.name in NET.services

    def wait_for_service(self, timeout_sec=None):
        end = time.monotonic() + (timeout_sec or 0)
        while not self.service_is_ready() and time.monotonic() < end:
            time.sleep(0.02)
        return self.service_is_ready()

    def remove_pending_request(self, future):
        pass

    def call_async(self, request):
        assert isinstance(request, self.kind.Request)
        future, (kind, callback) = Future(), NET.services[self.name]
        assert kind is self.kind

        def work():
            response = _guard(callback, copy.deepcopy(request), kind.Response())
            assert isinstance(response, kind.Response)
            future.set(copy.deepcopy(response))
        threading.Thread(target=work, daemon=True).start()
        return future


class Time:
    def __init__(self, nanoseconds=0, clock_type=None):
        self.nanoseconds, self.clock_type = nanoseconds, clock_type

    def to_msg(self):
        return TYPES["builtin_interfaces/Time"](sec=self.nanoseconds // 10 ** 9, nanosec=self.nanoseconds % 10 ** 9)


class Logger:
    def __init__(self, name):
        self.name, self.lines = name, []

    def _add(self, msg):
        self.lines.append(str(msg))
    debug = info = warning = error = _add


class Node:
    def __init__(self, name):
        self.name, self.dead, self._logger, self._mine = name, False, Logger(name), []

    def get_logger(self):
        return self._logger

    def get_clock(self):
        return types.SimpleNamespace(now=lambda: Time(time.time_ns(), "ros"))

    def declare_parameter(self, name, default):
        value = NET.params.get(self.name, {}).get(name, default)
        assert type(value) is type(default), f"{self.name}.{name}: {value!r} is not {type(default).__name__}"
        return types.SimpleNamespace(value=value)

    def create_publisher(self, kind, topic, qos):
        return Publisher(kind, "/" + topic.lstrip("/"))

    def create_subscription(self, kind, topic, callback, qos, callback_group=None):
        self._mine.append(Subscription(self, kind, "/" + topic.lstrip("/"), callback))
        return self._mine[-1]

    def create_service(self, kind, name, callback, callback_group=None):
        NET.services[name] = (kind, callback)
        self._mine.append(name)

    def create_client(self, kind, name, callback_group=None):
        return Client(kind, name)

    def create_timer(self, period, callback, callback_group=None):
        def work():
            while not self.dead:
                time.sleep(period)
                try:
                    if not self.dead:
                        _guard(callback)
                except Exception:
                    pass
        threading.Thread(target=work, daemon=True).start()

    def destroy_node(self):
        self.dead = True
        with NET.lock:
            for item in self._mine:
                if isinstance(item, Subscription):
                    NET.subs[item.topic].remove(item)
                else:
                    NET.services.pop(item, None)


class GoalHandle:
    def __init__(self, request):
        self.request, self.status, self.feedback, self.is_cancel_requested = request, "running", [], False

    def publish_feedback(self, msg):
        msg.validate()
        self.feedback.append(msg)

    def succeed(self):
        self.status = "succeeded"

    def abort(self):
        self.status = "aborted"

    def canceled(self):
        self.status = "canceled"


class ActionServer:
    def __init__(self, node, kind, name, execute, callback_group=None, goal_callback=None, cancel_callback=None):
        NET.actions[name] = (kind, execute, goal_callback)


def send_goal(name, **fields):
    """(goal handle, thread, [result]) - the handle is None when the server refused the goal."""
    kind, execute, accept = NET.actions[name]
    request = kind.Goal(**fields)
    if accept(request) != "accept":
        return None, None, None
    handle, result = GoalHandle(request), []
    thread = threading.Thread(target=lambda: result.append(_guard(execute, handle)), daemon=True)
    thread.start()
    return handle, thread, result


class TransformBroadcaster:
    def __init__(self, node):
        self.pub = Publisher(TYPES["geometry_msgs/TransformStamped"], "/tf")

    def sendTransform(self, t):
        for one in t if isinstance(t, list) else [t]:
            q = one.transform.rotation
            assert math.isclose(q.x ** 2 + q.y ** 2 + q.z ** 2 + q.w ** 2, 1.0, abs_tol=1e-6)
            self.pub.publish(one)
            NET.last[f"tf {one.header.frame_id}->{one.child_frame_id}"] = one


def install():
    """Put the stand-in modules in sys.modules. Refuses to hide a real ROS 2."""
    import importlib.util
    if importlib.util.find_spec("rclpy") is not None:
        raise RuntimeError("a real rclpy is installed")

    def module(name, **items):
        m = sys.modules[name] = types.ModuleType(name)
        m.__dict__.update(items)
        parent, _, child = name.rpartition(".")
        if parent:
            setattr(sys.modules[parent], child, m)
        return m

    any_args = type("Any", (), {"__init__": lambda self, *a, **k: None})
    module("rclpy", create_node=Node)
    module("rclpy.node", Node=Node)
    module("rclpy.time", Time=Time)
    module("rclpy.utilities", remove_ros_args=lambda args: args)
    module("rclpy.callback_groups", ReentrantCallbackGroup=any_args, MutuallyExclusiveCallbackGroup=any_args)
    module("rclpy.executors", ExternalShutdownException=type("ExternalShutdownException", (Exception,), {}),
           MultiThreadedExecutor=any_args)
    module("rclpy.qos", QoSProfile=any_args, ReliabilityPolicy=types.SimpleNamespace(BEST_EFFORT=1),
           DurabilityPolicy=types.SimpleNamespace(TRANSIENT_LOCAL=1))
    module("rclpy.action", ActionServer=ActionServer, GoalResponse=types.SimpleNamespace(ACCEPT="accept", REJECT="no"),
           CancelResponse=types.SimpleNamespace(ACCEPT="accept"))
    module("tf2_ros", TransformBroadcaster=TransformBroadcaster, StaticTransformBroadcaster=TransformBroadcaster)
    for full, text in STANDARD.items():
        make_type(full, text)
    TYPES["sensor_msgs/Range"].ULTRASOUND = 0
    files = {f.stem: f.read_text() for f in (INTERFACES / "msg").glob("*.msg")}
    while files:                                             # a message after the ones it contains
        for stem, text in list(files.items()):
            if not any(f"deskbot_interfaces/{other}" in text for other in files if other != stem):
                make_type(f"deskbot_interfaces/{stem}", files.pop(stem))
    for pkg in sorted({k.split("/")[0] for k in TYPES}):
        module(pkg)
        module(f"{pkg}.msg", **{k.split("/")[1]: v for k, v in TYPES.items() if k.split("/")[0] == pkg})
    for folder, names in (("srv", ("Request", "Response")), ("action", ("Goal", "Result", "Feedback"))):
        made = {}
        for f in (INTERFACES / folder).glob(f"*.{folder}"):
            parts = f.read_text().split("\n---\n")
            assert len(parts) == len(names), f.name
            made[f.stem] = types.SimpleNamespace(**{n: make_type(f"deskbot_interfaces/{f.stem}_{n}", p)
                                                    for n, p in zip(names, parts)})
        module(f"deskbot_interfaces.{folder}", **made)
