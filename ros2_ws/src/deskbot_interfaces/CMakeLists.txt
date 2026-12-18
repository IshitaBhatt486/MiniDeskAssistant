cmake_minimum_required(VERSION 3.8)
project(deskbot_interfaces)

find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/RobotState.msg"
  "msg/Detection.msg"
  "msg/Detections.msg"
  "msg/NodeState.msg"
  "msg/Display.msg"
  "msg/Announcement.msg"
  "msg/UserCommand.msg"
  "srv/Command.srv"
  "srv/StartMove.srv"
  "action/Move.action"
  "action/GoTo.action"
  DEPENDENCIES std_msgs
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()
