# The robot as ROS 2 nodes (18 Dec 2026)

`ros2_ws/` runs the robot as ten ROS 2 nodes instead of one program. `legacy/simplified_code.py` is unchanged and
still works on its own; the nodes import its classes, so both behave the same and share the calibration, models and
saved data. Run one or the other, not both: they need the same GPIO pins and port 8080.

**Tests:** 29 of 29 pass in simulation, with a stand-in for `rclpy` (see [Tests](#tests)).

## Nodes

| Node | Runs | Commands it owns |
|---|---|---|
| `base` | motors, encoders, sonars, edge sensors, IMU, touch pad, lift detection, calibration, **all safety stops** | `forward` `back` `left` `right` `turn` `spin` `stop` `speed` `status` `calibrate` `obstacles` `motors` `map reset` ... |
| `mapping` | sonar map, objects on the map, SLAM | `slam` `objects` `where is` |
| `navigator` | trips | `go to` `find` `go home` `map scan` |
| `camera` | Pi camera or webcam, photos | `photo` `invert` |
| `detector` | YOLO26n (NCNN), or the simulated desk | `see` `detect` |
| `people` | face me, greeter, focus timer | `face me` `greet` `people` `focus` |
| `oled` | the screen | `oled` |
| `phone` | Bluetooth presence | `phone` |
| `assistant` | Groq/Claude/offline rules, tasks, reminders, ideas, web APIs | `ask` `todo` `remind` `idea` `weather` ... |
| `dashboard` | web page, sounds, voices, dance, gestures, rock paper scissors (they use the browser) | `dance` `sound` `voice` `rps` `gesture` `links` |

Only `base` can move the robot. Its 50 Hz loop reads the sensors and stops the motors inside one process, so no topic
or other node is between a sensor and a stop. If another node crashes, the launch file restarts it and `base` carries
on; every move ends by itself (30 s at most).

## Build and run

Ubuntu 24.04 with ROS 2 Jazzy (including Ubuntu on the Pi), from the repository:

```bash
cd ros2_ws
rosdep install --from-paths src --ignore-src -r -y
colcon build --symlink-install
source install/setup.bash
ros2 launch deskbot_ros deskbot.launch.py sim:=true camera:=false     # laptop
ros2 launch deskbot_ros deskbot.launch.py                             # robot
```

Python packages that rosdep does not install: `gpiozero lgpio smbus2 luma.oled ncnn bleak edge-tts`. A missing one only
turns its feature off (except gpiozero/lgpio: without them `base` falls back to simulation and says so).

**Raspberry Pi OS** has no ROS 2 packages, so use Docker there (stop `simplified_code.py` first):

```bash
docker build -t deskbot-ros ros2_ws/docker
docker run --rm -it --net=host --ipc=host --privileged -v "$PWD":/robot deskbot-ros \
    bash -lc "cd ros2_ws && colcon build"
docker run --rm -it --net=host --ipc=host --privileged -v "$PWD":/robot -v /run/dbus:/run/dbus deskbot-ros
```

`--privileged` gives the container the GPIO and I2C devices, and with them full control of the Pi. `picamera2` is not in
the container. Stream the Pi camera from the host and read that instead:

```bash
rpicam-vid -t 0 --width 640 --height 480 --framerate 15 --codec mjpeg --listen -o tcp://127.0.0.1:8888
ros2 launch deskbot_ros deskbot.launch.py camera_source:=tcp://127.0.0.1:8888
```

`simplified_code.py` is found in `legacy/` of the repository, then in the home folder. Set `DESKBOT_CORE` to its path if
it is elsewhere.

Launch arguments (`ros2 launch deskbot_ros deskbot.launch.py --show-args`): `sim basic camera camera_source detect model
oled bluetooth assistant ai slam edges ignore_obstacles speed port https_port`. `basic:=true` starts only base, mapping,
navigator and dashboard. Each node is its own Python process, so on the Pi switch off what you don't need.

## Using it

```bash
ros2 run deskbot_ros console                         # the robot> prompt
ros2 run deskbot_ros console forward 30cm            # one command
ros2 action send_goal -f /deskbot/move deskbot_interfaces/action/Move "{direction: forward, distance_m: 0.3}"
ros2 action send_goal -f /deskbot/go_to deskbot_interfaces/action/GoTo "{target: cup}"
ros2 run teleop_twist_keyboard teleop_twist_keyboard --ros-args -p speed:=0.12 -p turn:=1.5
```

The dashboard is at `http://<address>:8080`, as before.

## Topics, services, actions

| Name | Type | |
|---|---|---|
| `/cmd_vel` (in) | `geometry_msgs/Twist` | drive; stops 0.5 s after the last message |
| `/odom`, TF `odom -> base_link` | `nav_msgs/Odometry` | 20 Hz. The speed in it is what the motors were told, not measured |
| `/map`, TF `map -> odom` | `nav_msgs/OccupancyGrid` | 5 Hz, 80 x 80 cells of 5 cm. The TF is SLAM's correction |
| `/trail` | `nav_msgs/Path` | where it drove, for RViz |
| `/sonar/{front,left,right,rear}` | `sensor_msgs/Range` | `inf` = nothing in range; no message = no reading |
| `/floor/{front,rear}`, `/touch` | `std_msgs/Bool` | true = desk below / touched |
| `/imu/data` | `sensor_msgs/Imu` | heading and turn rate only |
| `/joint_states` | `sensor_msgs/JointState` | wheel angles |
| `/camera/image/compressed` | `sensor_msgs/CompressedImage` | made only while someone listens |
| `/deskbot/detections` | `deskbot_interfaces/Detections` | ~3 Hz |
| `/deskbot/state` | `deskbot_interfaces/RobotState` | 20 Hz, all of the fast state in one message |
| `/deskbot/nodes` | `deskbot_interfaces/NodeState` | each node's slower status as JSON (dashboard cards, notes) |
| `/deskbot/{event,sound,display,say}` | | log lines, sound effects, OLED texts and faces, spoken messages |
| `/deskbot/user_command` | `deskbot_interfaces/UserCommand` | a person did something: trips, dances and AI plans end |
| `/deskbot/<node>/command` (service) | `Command` | a command line; every node but `base` passes on what it does not own |
| `/deskbot/base/start_move` (service) | `StartMove` | start one move, without waiting for its end |
| `/deskbot/move`, `/deskbot/go_to` (actions) | `Move`, `GoTo` | with feedback and cancel. `go_to` also takes `home` and `scan` |

## How it works

- **Proxy robot** (`proxy.py`). The feature classes all work on a `robot` object. In every node except `base` that object
  is a `RobotProxy`: the same class, with pose, readings, move and so on filled from `/deskbot/state`, and with small
  stand-ins for features that run elsewhere (`robot.oled.say()` publishes on `/deskbot/display`). So the feature
  classes run unchanged.
- **Routing** (`convert.py`, `OWNERS`). `execute("focus 25")` is sent to the node that owns the word. A new command word
  in `simplified_code.py` must be added there; a test fails if it is missing.
- **Replies and state in order.** A reply can overtake the state topic, and the navigator would think a move had already
  ended. So replies carry `state_seq`, and the caller waits until it has that state.
- **Who cancels what.** A person's command ends a running trip, dance or AI plan in any node. The message has a time
  stamp, so one given before the trip but delivered late does not end it.
- **Poses.** `base` only does odometry. SLAM's correction lives in `mapping` and is applied by the proxies. `pose_epoch`
  changes when the pose restarts (map reset, put down somewhere new, `base` restarted), and the map restarts with it.
- **`/cmd_vel`** (`base_robot.py`) is a normal move with its own wheel speeds: all safety rules apply, and a curve must be
  safe for driving and for turning. Speeds above the motors' limit (0.25 m/s) are scaled down, keeping the curve. Below
  roughly 0.05 m/s the motors may not turn.
- **Base gone.** After 1 s without state, every proxy reports "not answering", no move and no readings. Commands return
  "Not moving: ...".

## Tests

```bash
python -m unittest tests.test_ros2_nodes -v
```

About 40 s, no ROS needed: `tests/fake_ros.py` replaces `rclpy`. All ten nodes run in one process on the simulated desk,
with a copy of `simplified_code.py` in a temporary folder. Message classes are built from the real `.msg`, `.srv` and
`.action` files and refuse wrong fields and types. Covered: both actions, `/cmd_vel` and its safety stops, trips,
cancelling, lifting, SLAM correction, video with boxes, the dashboard API, the assistant, dance, and losing and
restarting `base`.

**Result (18 Dec 2026, laptop, simulated desk): 29 tests, all passed**, in four runs in a row.

First checks on the robot: `colcon build`, the `sim:=true` launch, then on the robot with its wheels off the
desk `console forward 0.5`, `console stop`, and a hand in front of the front sonar during `console forward 5`.

## Known limits

- **`go home` fails with "no free path"**, here and in the one-file program, unless the robot is already there.
  `plan_path` wants a cell centre within `NAV_ARRIVE_M` (3 cm) of (0, 0), but the nearest ones are 3.54 cm away. Planning
  with `max(reach, CELL_M)` in `Navigator._plan` gives it a path.
- The distances are only as good as the calibration: `CAL_WHEEL_DIAMETER_M` in `simplified_code.py` is 6.66 m, which is
  ignored at start (65 mm is used). Re-run `legacy/calibrate.py`.
- No URDF and no laser scan, so RViz shows frames, ranges, map and trail, and Nav2 would need more work.
- The nodes must run on one computer: the dashboard reads the ideas file directly.
