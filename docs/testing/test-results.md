# Test results

Every recorded result in one place, with where it was measured. Run the tests again with `bash tools/run_tests.sh`
(no hardware needed).

## Automated tests (18 Dec 2026, Windows laptop, simulated hardware)

**414 tests in 21 modules: 411 passed, 0 failed, 3 skipped** (skipped tests need an optional package or the Pi).

| Module | Covers | Tests | Result |
| --- | --- | ---: | --- |
| `test_assistant` | voice assistant, commands, phone presence | 24 | 24 passed |
| `test_bench` | benchmark metrics | 6 | 6 passed |
| `test_buddy` | tasks, reminders, notifications, sounds | 27 | 27 passed |
| `test_companion` | IMU, PID, lift, gestures, eyes, calibration | 44 | 44 passed |
| `test_companion_extras` | voices, health check, saved outputs | 17 | 17 passed |
| `test_full` | wake word, routines, games, guard, briefings | 26 | 26 passed |
| `test_hardware_test` | the hardware test menu | 8 | 8 passed |
| `test_hub` | ideas, focus mode, accounts and their security | 21 | 20 passed, 1 skipped |
| `test_laptop_speaker` | robot sound played on the laptop | 12 | 12 passed |
| `test_mapping` | occupancy grid, object fusion | 19 | 19 passed |
| `test_nav_memory` | saved places and navigation memory | 12 | 12 passed |
| `test_navigation` | planners, routes, safety rules | 25 | 25 passed |
| `test_ncnn_detector` | detector and tracker against Ultralytics | 11 | 11 passed |
| `test_pro` | touch, IMU events, Groq, dashboard settings | 51 | 51 passed |
| `test_reliability` | sensor filter, stuck wheels | 16 | 16 passed |
| `test_ros2_nodes` | the ten ROS 2 nodes, actions and topics | 29 | 29 passed |
| `test_runtime` | processes, safety stops, scheduling | 18 | 18 passed |
| `test_sim_console` | the simulation console | 12 | 12 passed |
| `test_simplified_fixes` | sonar scanner, time words, offline voice rules | 13 | 11 passed, 2 skipped |
| `test_slim_deps` | smaller dependencies | 13 | 13 passed |
| `test_system` | the whole robot on a simulated desk | 10 | 10 passed |

## Measured on the robot (Raspberry Pi 4)

| What | Result | Date |
| --- | --- | --- |
| Sonars pinged one at a time instead of together | left 200 cm, right 55-57 cm, rear 28 cm, all steady, no false short readings. Before: 11 false readings in 4 s on the right, 70 on the rear | 23 Nov 2026 |
| 50 Hz control loop, full program, motors unpowered | 50 ticks/s, 17 late ticks in about 6 min | 25 Nov 2026 |
| Processor load, dashboard open in the Pi's own browser | 93 % of 4 cores, 80 °C; the robot program used 158 % of one core | 25 Nov 2026 |
| Motor priority (simulated hardware, on the Pi) | 2 motor/sensor threads at nice 0, the other 21 at nice 10 | 25 Nov 2026 |
| I2C bus | OLED at 0x3c and MPU-6050 at 0x68 | 24 Nov 2026 |

Details: [simplified-code.md](../software/simplified-code.md).

## Simplified program on the laptop, simulated desk (24-27 Nov 2026)

| What | Result |
| --- | --- |
| `forward 20cm` / `forward 10 cm` / `back 15cm` with encoders | 19.5 / 9.6 / 14.8 cm |
| `left`, `right`, `turn 45`, `spin` with the gyro | 88°, 90°, 45°, 358° |
| Lift while driving | detected after 0.41 s (IMU) and 0.44 s (no IMU); the move stopped |
| Objects on the map, distance from their true position | cup 0.3, keyboard 0.2, book 3.1, teddy bear 3.2, bottle 3.8 cm |
| `go to the cup` | stopped 19-22 cm in front of it, in 9-10 s |
| Calibration script on a robot with wrong wheel size, reversed encoder and weak motor | 30.0 cm with 0.1 cm drift by round 3; turns 90.1° from round 2 |
| Face detection, real laptop webcam | a face in 87 of 88 checks, 16 ms per frame |

## Digital twin (MATLAB, 26 Nov 2026)

13 of 13 self-tests pass. All scenarios: [observations.md](../../digital_twin/outputs/observations.md).

| Scenario | Result |
| --- | --- |
| `forward 30cm`, encoders / timed | 28.6 cm / 21.1 cm |
| `turn 90`, gyro / timed | 91.1° / 55.9° |
| Obstacle stop (limit 20 cm) | 17.0 cm real gap after coasting |
| Desk edge | stopped 20 ms after the IR sensor first saw no desk |
| Jammed wheel | found after 0.80 s |
| `go to the cup` | arrived, 21.0 cm gap |
| 40 random robots, `forward 30cm` | encoders −0.9 ± 0.7 cm, timed −9.6 ± 2.7 cm |
| 40 random robots, `turn 90` | gyro +2.4 ± 1.4°, timed −29.3 ± 8.2° |

## Benchmarks (laptop, 15-18 Nov 2026)

| What | Result |
| --- | --- |
| Object detection, 60 COCO images at 320 px, normal light | mAP50 0.417, precision 89 %, recall 29 % |
| The same, dim / dark / almost dark | mAP50 0.328 / 0.252 / 0.078 |
| Tracking on a simulated camera, fixed / adaptive detection | HOTA 0.823 / 0.806, with 136 / 61 detector runs |
| Odometry, simulated square, wheels 5 % slower than assumed | 1.88 cm RMSE, 3.93 cm at most |
| Planning time | A* 14.6 ms, Theta* 23.0 ms, visibility 16.8 ms, costmap 3.4 ms |

Details: [benchmark.md](benchmark.md).
