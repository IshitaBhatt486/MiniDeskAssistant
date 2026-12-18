# ROS 2 Jazzy with what the robot's nodes need. For Raspberry Pi OS, which has no ROS 2 packages of its own.
#   docker build -t deskbot-ros ros2_ws/docker          See docs/software/ros2.md for the run command.
FROM ros:jazzy-ros-base

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3-numpy python3-opencv python3-pil python3-pip \
      python3-gpiozero python3-lgpio python3-smbus2 openssl \
 && rm -rf /var/lib/apt/lists/*

# ncnn without its dependencies: they would put a second OpenCV over the one from apt
RUN pip install --break-system-packages --no-cache-dir luma.oled bleak edge-tts \
 && pip install --break-system-packages --no-cache-dir --no-deps ncnn

ENV GPIOZERO_PIN_FACTORY=lgpio
WORKDIR /robot
CMD ["bash", "-lc", "source ros2_ws/install/setup.bash && ros2 launch deskbot_ros deskbot.launch.py"]
