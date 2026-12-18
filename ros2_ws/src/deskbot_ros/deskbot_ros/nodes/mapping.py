"""mapping: the sonar map, the objects on it and SLAM -> map, and the map -> odom correction."""

import time
from array import array

from deskbot_interfaces.msg import Detections
from geometry_msgs.msg import PoseStamped, TransformStamped
from nav_msgs.msg import OccupancyGrid, Path
from tf2_ros import TransformBroadcaster

from ..convert import grid_to_percent, yaw_quaternion
from ..mapview import MAP_QOS
from ..node import DeskbotNode, run
from ..proxy import STILL


class MappingNode(DeskbotNode):
    SHORT = "mapping"
    STATE_PERIOD_S = 0.2

    def setup(self):
        r = self.robot
        self.epoch = r.epoch
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        self.pub_map = self.create_publisher(OccupancyGrid, "map", MAP_QOS)
        self.pub_trail = self.create_publisher(Path, "trail", 1)
        self.tf = TransformBroadcaster(self)
        r.add("slam", self.part("SLAM", self.core.Slam, r, enabled=self.opt("slam", False)))
        self.every(0.2, self.step)

    def step(self):
        """5 times a second, like the control loop of the one-file program."""
        r, now = self.robot, time.monotonic()
        with r.lock:
            epoch, pose, readings, online = r.epoch, r.pose, r.readings, r.online()
        if epoch != self.epoch:                      # the pose restarted at (0, 0): so does the map
            self.epoch = epoch
            r.set_correction(STILL, epoch)
            r.map.reset()
            r.objects.reset()
            if r.slam is not None:
                r.slam.reset()
        if online and not r.lift["lifted"]:
            r.map.update(pose, readings["sonar"], readings["floor"])
            r._update_objects(now, readings)
        self.publish_map()

    def publish_map(self):
        c, r = self.core, self.robot
        stamp = self.get_clock().now().to_msg()
        with r.map.lock:
            cells, trail = grid_to_percent(r.map.grid, c.CLAMP), list(r.map.trail)
        grid = OccupancyGrid(data=array("b", cells))
        grid.header.stamp, grid.header.frame_id = stamp, "map"
        grid.info.resolution, grid.info.width, grid.info.height = float(c.CELL_M), c.MAP_N, c.MAP_N
        grid.info.origin.position.x = grid.info.origin.position.y = -c.MAP_SIZE_M / 2
        self.pub_map.publish(grid)
        if self.pub_trail.get_subscription_count() > 0:              # for RViz only
            path = Path()
            path.header.stamp, path.header.frame_id = stamp, "map"
            for x, y in trail:
                p = PoseStamped()
                p.header.frame_id = "map"
                p.pose.position.x, p.pose.position.y = float(x), float(y)
                path.poses.append(p)
            self.pub_trail.publish(path)
        x, y, th = r.correction
        t = TransformStamped()
        t.header.stamp, t.header.frame_id, t.child_frame_id = stamp, "map", "odom"
        t.transform.translation.x, t.transform.translation.y = float(x), float(y)
        q = t.transform.rotation
        q.x, q.y, q.z, q.w = yaw_quaternion(th)
        self.tf.sendTransform(t)

    def features(self):
        r = self.robot
        with r.lock:
            correction, epoch = r.correction, r.epoch
        with r.map.lock:
            edges, trail = [list(e) for e in r.map.edges], list(r.map.trail)
        slam = r.local.get("slam")
        return {"slam": slam.info() if slam else None, "correction": list(correction), "epoch": epoch,
                "objects": r.objects.dump(), "edges": edges, "trail": trail,
                "raw_trail": slam.trail() if slam else []}


def main(args=None):
    run(MappingNode, args=args)


if __name__ == "__main__":
    main()
