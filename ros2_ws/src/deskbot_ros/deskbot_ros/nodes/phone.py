"""phone: is the owner's phone near? (Bluetooth LE)"""

from ..node import DeskbotNode, run


class PhoneNode(DeskbotNode):
    SHORT = "phone"

    def setup(self):
        r = self.robot
        r.add("phone", self.part("bluetooth phone", self.core.PhonePresence, r, sim=r.hw.mode == "simulation"))

    def features(self):
        p = self.robot.local.get("phone")
        return {"phone": p.info()} if p else {}


def main(args=None):
    run(PhoneNode, args=args)


if __name__ == "__main__":
    main()
