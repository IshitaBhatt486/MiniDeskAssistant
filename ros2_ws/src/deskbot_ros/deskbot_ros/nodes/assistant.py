"""assistant: questions (offline rules, Groq, Claude), tasks and reminders, ideas, and the free web APIs."""

from deskbot_interfaces.msg import Announcement, Detections

from ..mapview import MapView
from ..node import DeskbotNode, run


class AssistantNode(DeskbotNode):
    SHORT = "assistant"
    view = None

    def setup(self):
        c, r = self.core, self.robot
        self.view = MapView(self, grid=False)
        self.listen(Detections, "/deskbot/detections", r.detector.on_detections)
        r.add("tasks", self.part("tasks", c.TaskList))
        r.add("ideas", self.part("ideas", c.Ideas))
        r.add("apis", self.part("web APIs", c.WebApis))
        r.add("assistant", self.part("assistant", c.Assistant, r, enabled=self.opt("ai", True),
                                     groq_model=self.opt("groq_model", c.AI_GROQ_MODEL),
                                     claude_model=self.opt("claude_model", c.AI_CLAUDE_MODEL)))
        if "assistant" in r.local:
            self.listen(Announcement, "/deskbot/say", lambda m: r.assistant.announce(m.text, m.mood))
        if r.tasks is not None:
            self.part("reminders", c.Reminders, r, r.tasks)

    def on_features(self, node, data):
        if self.view is not None:
            self.view.on_features(node, data)

    def features(self):
        own = self.robot.local
        out = {name: own[name].info() for name in ("assistant", "ideas", "apis") if name in own}
        if "tasks" in own:
            out["tasks"] = own["tasks"].describe()
        out["accounts"] = self.core.accounts_info(self.robot)
        return out


def main(args=None):
    run(AssistantNode, args=args)


if __name__ == "__main__":
    main()
