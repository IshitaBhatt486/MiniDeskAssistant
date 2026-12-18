# Documentation

Grouped by topic. The overview is in the [main README](../README.md).

## Hardware

| File | Contents |
| --- | --- |
| [`order.md`](hardware/order.md) | Build order |
| [`components.md`](hardware/components.md) | Parts list |
| [`pins.md`](hardware/pins.md) | Full wiring |
| [`camera.md`](hardware/camera.md) | Camera test: terminal image rendering, troubleshooting |
| [`microphone.md`](hardware/microphone.md) | Electret mic: how to connect it, the mic test, troubleshooting |
| [`config.md`](hardware/config.md) | `robot_config.py`: pin config, who reads it, validation |
| [`multisonar.md`](hardware/multisonar.md) | Four ultrasonic sensors: wiring, safety rules, code, tests |
| [`encoders.md`](hardware/encoders.md) | Wheel encoders: wiring, calibration, odometry, stuck-wheel detection |
| [`chassis.md`](hardware/chassis.md) | Chassis design notes |
| [`notes.md`](hardware/notes.md) | Short notes on encoders and motor control |

## Setup

| File | Contents |
| --- | --- |
| [`run-prototype.md`](setup/run-prototype.md) | What is in `run_prototype/` (the only folder the Pi needs) and the short Pi quick start |
| [`local-only.md`](setup/local-only.md) | running the robot with no internet, no cloud and no API costs (Ollama, Tesseract, local Whisper) |
| [`install-on-raspberry-pi.md`](setup/install-on-raspberry-pi.md) | Step-by-step install on a Raspberry Pi: card, copy, setup, calibration, start, updates, troubleshooting |
| [`deploy.md`](setup/deploy.md) | Copy to the Pi (`deploy.sh`: only changed files + missing packages, clean-up), Wi-Fi hotspot, start on boot (systemd) |
| [`laptop-speaker.md`](setup/laptop-speaker.md) | The laptop as the robot's speaker until one is wired: `/speaker`, the Speaker box, `speaker_output` / `DESKBOT_SPEAKER` |
| [`error-recovery.md`](setup/error-recovery.md) | Errors explained instead of tracebacks: `.venv` auto-switch, missing-package install offer, menu keeps running, saved tracebacks |
| [`slim-dependencies.md`](setup/slim-dependencies.md) | numpy instead of scipy, whisper.cpp instead of faster-whisper, Claude over HTTPS, what setup removes, sizes |
| [`pi.md`](setup/pi.md) | Pi setup, testing, GPIO notes |
| [`software-stack.md`](setup/software-stack.md) | Software used |

## Software

| File | Contents |
| --- | --- |
| [`run-prototype-fixes.md`](software/run-prototype-fixes.md) | Bugs found in the simplified version and fixed in run_prototype (sequential sonars, lift timing, offline voice rules, ...) |
| [`navigation.md`](software/navigation.md) | Obstacle-to-obstacle navigation: adaptive planner selection, safety-aware routes, replanning, search, home, no-go zones, confidence, limits |
| [`deskbot.md`](software/deskbot.md) | The full app: commands, scripts, CLI, package layout, server, threads, tests, install |
| [`runtime.md`](software/runtime.md) | Four processes on four cores: scheduling, shared memory, newest-command-wins, detect-every-N, face the user |
| [`ncnn-detector.md`](software/ncnn-detector.md) | YOLO26n on NCNN without PyTorch: every step, ByteTrack in numpy, export in a temporary venv, sizes, verification |
| [`vision.md`](software/vision.md) | Camera + YOLO26n (NCNN) + ByteTrack: research, latency design, model export, geometry, measurements |
| [`fusion.md`](software/fusion.md) | Geometric / semantic / heatmap maps: maths, staleness, sensor fusion, tunables, verification |
| [`mapping.md`](software/mapping.md) | Occupancy grid mapping: design, maths, threading, API, tests |
| [`simplified-code.md`](software/simplified-code.md) | One-file CLI + dashboard: commands, safety, map, camera, errors |
| [`ros2.md`](software/ros2.md) | The robot as ROS 2 nodes: build, topics, actions, how it works, limits |

## Features

| File | Contents |
| --- | --- |
| [`companion.md`](features/companion.md) | `main.py`: IMU, PID control, pick-up handling, gestures, OLED eyes, calibration, saved outputs |
| [`full.md`](features/full.md) | `main.py full`: wake word, routines, smart home, reader, local AI, games, hydration, briefings, faces, guard, Telegram, feature switches |
| [`pro.md`](features/pro.md) | `main.py pro`: configurable dashboard and themes, touch pads, MPU-6050 events, voice studio and profiles, Groq brain, accounts and APIs |
| [`hub.md`](features/hub.md) | `main.py hub`: ideas, focus mode, Google Calendar, Spotify, connected accounts and their security, API costs |
| [`buddy.md`](features/buddy.md) | `main.py buddy`: spoken task list, deadlines, reminders, celebrations, phone notifications read aloud, sound effects |
| [`assistant.md`](features/assistant.md) | Voice assistant: STT, Claude brain + tools, JSON commands, chipmunk voice, remote, spoken warnings, live mapping |
| [`presence.md`](features/presence.md) | Bluetooth LE phone: wake/sleep, find my phone (RSSI scan), lift detection → new map |

## Testing

| File | Contents |
| --- | --- |
| [`test-results.md`](testing/test-results.md) | Every test result: automated, robot, simulation, digital twin, benchmarks |
| [`sim-console.md`](testing/sim-console.md) | `tools/sim_console.py`: every feature from one terminal in simulation; the Windows speech-to-text backend |
| [`benchmark.md`](testing/benchmark.md) | Benchmarks: lighting and tracking tests plus the open-source suite in `benchmarks.py` |
| [`hardware-test.md`](testing/hardware-test.md) | `hardware_test.py`: every hardware test in one file, design, standalone pins |
| [`sensor-tests.md`](testing/sensor-tests.md) | Sensor test: menu, live readings, what to look for |
| [`robot-shell.md`](testing/robot-shell.md) | `robot_shell.py`: every command, units, find/goto/home maths, safety, inline display |
| [`e2e-test.md`](testing/e2e-test.md) | `test_e2e.py`: standalone run of every feature, what each shows, safety, sim |

The README banner and icon: [`readme-art.md`](readme-art.md).
