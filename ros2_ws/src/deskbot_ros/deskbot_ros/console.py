"""The robot> prompt, or one command:  ros2 run deskbot_ros console [forward 30cm]"""

import sys
import threading

import rclpy
from deskbot_interfaces.srv import Command
from rclpy.executors import ExternalShutdownException
from rclpy.utilities import remove_ros_args

from .convert import owner_of

HELPER = "navigator"        # any node but base answers 'help' and passes on what it does not own


def ask(node, text):
    target = owner_of(text) or HELPER
    client = node.create_client(Command, f"/deskbot/{target}/command")
    try:
        if not client.wait_for_service(timeout_sec=2.0):
            return f"The {target} node is not running"
        future, done = client.call_async(Command.Request(text=text, source="user")), threading.Event()
        future.add_done_callback(lambda _: done.set())
        return future.result().reply if done.wait(90.0) else f"The {target} node did not answer"
    finally:
        node.destroy_client(client)


def main(args=None):
    words = remove_ros_args(args=args if args is not None else sys.argv)[1:]
    rclpy.init(args=args)
    node = rclpy.create_node("deskbot_console")

    def spin():
        try:
            rclpy.spin(node)
        except ExternalShutdownException:
            pass
    spinner = threading.Thread(target=spin, daemon=True)
    spinner.start()
    try:
        if words:
            print(ask(node, " ".join(words)))
            return
        print("Type 'help' for commands, 'quit' to leave (the robot keeps running)")
        while True:
            text = input("robot> ").strip()
            if text.lower() in ("quit", "exit", "q"):
                break
            if text:
                print(ask(node, text))
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        rclpy.try_shutdown()
        spinner.join(timeout=1.0)


if __name__ == "__main__":
    main()
