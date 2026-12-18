"""All nodes of the robot:  ros2 launch deskbot_ros deskbot.launch.py [sim:=true] [basic:=true] [camera:=false] ..."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue

ARGS = [("sim", "false", "simulated robot and desk, no GPIO"),
        ("basic", "false", "only base, mapping, navigator and dashboard"),
        ("camera", "true", "start the camera node"),
        ("camera_source", "", "video URL for OpenCV instead of the Pi camera / webcam 0"),
        ("detect", "true", "start the object detector"),
        ("model", "", "NCNN model folder (default: searched)"),
        ("oled", "true", "start the OLED node"),
        ("bluetooth", "true", "start the phone node"),
        ("assistant", "true", "start the assistant node"),
        ("ai", "true", "false: offline rules only"),
        ("slam", "false", "start with SLAM on"),
        ("edges", "true", "false: ignore the edge sensors"),
        ("ignore_obstacles", "false", "true: the sonars never stop a move"),
        ("speed", "0.5", "motor speed 0.1-1"),
        ("port", "8080", "dashboard port"),
        ("https_port", "8443", "https dashboard for the microphone, 0 = off")]


def value(name, kind):
    return ParameterValue(LaunchConfiguration(name), value_type=kind)


def unless_basic(*names):
    """Start the node when basic is off and none of `names` is false."""
    on = ["'", LaunchConfiguration("basic"), "'.lower() != 'true'"]
    for n in names:
        on += [" and '", LaunchConfiguration(n), "'.lower() == 'true'"]
    return IfCondition(PythonExpression(on))


def node(name, condition=None, **parameters):
    return Node(package="deskbot_ros", executable=name, name=f"deskbot_{name}", output="screen", condition=condition,
                parameters=[parameters] if parameters else [], respawn=True, respawn_delay=2.0)


def generate_launch_description():
    port = value("port", int)
    return LaunchDescription(
        [DeclareLaunchArgument(n, default_value=d, description=h) for n, d, h in ARGS] + [
            node("base", sim=value("sim", bool), speed=value("speed", float), edges=value("edges", bool),
                 ignore_obstacles=value("ignore_obstacles", bool), dashboard_port=port),
            node("mapping", slam=value("slam", bool)),
            node("navigator"),
            node("dashboard", port=port, https_port=value("https_port", int)),
            node("camera", unless_basic("camera"), source=value("camera_source", str)),
            node("detector", unless_basic("detect"), model=value("model", str)),
            node("people", unless_basic(), camera=value("camera", bool)),
            node("oled", unless_basic("oled"), dashboard_port=port),
            node("phone", unless_basic("bluetooth")),
            node("assistant", unless_basic("assistant"), ai=value("ai", bool)),
        ])
