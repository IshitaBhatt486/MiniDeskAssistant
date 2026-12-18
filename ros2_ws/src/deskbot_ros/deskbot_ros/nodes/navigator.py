"""navigator: 'go to the cup', 'go home', 'map scan' - as commands and as the /deskbot/go_to action."""

import math
import time

from deskbot_interfaces.action import GoTo
from deskbot_interfaces.msg import Detections
from rclpy.action import ActionServer, CancelResponse, GoalResponse

from ..mapview import MapView
from ..node import DeskbotNode, run


class NavigatorNode(DeskbotNode):
    SHORT = "navigator"
    STATE_PERIOD_S = 0.2
    view = None

    def setup(self):
        r = self.robot
        self.view = MapView(self)
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        r.add("nav", self.core.Navigator(r))
        self.trip_server = ActionServer(self, GoTo, "/deskbot/go_to", self.run_trip, callback_group=self.group,
                                        goal_callback=lambda goal: GoalResponse.ACCEPT if goal.target.strip()
                                        else GoalResponse.REJECT,
                                        cancel_callback=lambda _: CancelResponse.ACCEPT)

    def on_features(self, node, data):
        if self.view is not None:
            self.view.on_features(node, data)

    def features(self):
        return {"nav": self.robot.nav.info()}

    def cancel(self):
        nav = self.robot.nav
        if not nav.busy():
            return "Not going anywhere"
        nav._run_id += 1                             # the trip's thread sees it and stops the move it is waiting for
        nav.state.update(active=False, step="", result="cancelled")
        return "Trip cancelled"

    def run_command(self, text, source):
        if text.strip().lower() == "nav cancel":
            return self.cancel()
        return super().run_command(text, source)

    def run_trip(self, goal):
        r, nav, result = self.robot, self.robot.nav, GoTo.Result()
        target = goal.request.target.strip().lower()
        before = nav._run_id
        text = "map scan" if target == "scan" else f"{'find' if goal.request.face_only else 'go to'} {target}"
        result.message = r.execute(text)
        mine = nav._run_id
        if mine == before:                           # refused: lifted, no detection, ...
            goal.abort()
            return result
        while nav.busy() and nav._run_id == mine and not self.stopping.is_set():
            if goal.is_cancel_requested:
                self.cancel()
                goal.canceled()
                result.message = "cancelled"
                return result
            s, (x, y, _) = nav.state, r.pose
            far = math.hypot(s["x"] - x, s["y"] - y) if s.get("x") is not None else -1.0
            goal.publish_feedback(GoTo.Feedback(step=s["step"], distance_m=float(far)))
            time.sleep(0.1)
        result.message = nav.state["result"] if nav._run_id == mine else "another trip or a cancel replaced it"
        result.success = result.message.startswith(("arrived", "found", "done"))
        if result.success:
            goal.succeed()
        else:
            goal.abort()
        return result


def main(args=None):
    run(NavigatorNode, args=args)


if __name__ == "__main__":
    main()
