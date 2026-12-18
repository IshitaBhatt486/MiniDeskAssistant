"""Keeps a proxy robot's map, objects and SLAM correction like those of the mapping node."""

from nav_msgs.msg import OccupancyGrid
from rclpy.qos import DurabilityPolicy, QoSProfile

from .convert import percent_to_grid

MAP_QOS = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL)      # a late subscriber gets the last map


class MapView:
    def __init__(self, node, grid=True):
        self.node = node
        if grid:
            node.listen(OccupancyGrid, "map", self.on_map, MAP_QOS)
        self.on_features("mapping", node.others.get("mapping") or {})

    def on_map(self, msg):
        c, m = self.node.core, self.node.robot.map
        rows = percent_to_grid(msg.data, c.MAP_N, c.CLAMP)
        with m.lock:
            m.grid, m._rows = rows, None

    def on_features(self, node, data):
        if node != "mapping" or "epoch" not in data:
            return
        r = self.node.robot
        r.set_correction(data["correction"], data["epoch"])
        r.objects.load(data["objects"])
        with r.map.lock:
            r.map.edges = {tuple(e) for e in data["edges"]}
            r.map.trail.clear()
            r.map.trail.extend(tuple(p) for p in data["trail"])
            r.map._rows = None
