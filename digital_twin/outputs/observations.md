# Digital twin observations

Generated 2026-11-26 22:04 by `run_simplified_twin` from `legacy/simplified_code.py`.
55 constants were read from the program (CAMERA_HFOV_DEG, CAMERA_X_M, DEFAULT_WHEEL_DIAMETER, DETECT_PERIOD_S, DETECT_STALE_S, DRIVE_LEAD_M, ...). What the numbers mean: `digital_twin/docs/interpretation.md`.

## Self-test

- PASS  55 constants read from legacy/simplified_code.py
- PASS  desk and 5 objects read from SimHardware
- PASS  equal motors drive straight (0.00 deg)
- PASS  forward 30cm with encoders: 30.4 cm
- PASS  top speed 0.1250 m/s = speed x WHEEL_SPEED_AT_FULL
- PASS  turn 90 by gyro: 91.1 deg (left = +)
- PASS  front obstacle stops forward
- PASS  START_MARGIN refuses to start inside 23 cm
- PASS  never touches the book
- PASS  front IR stops at the desk edge
- PASS  stuck wheel found 0.80 s after the jam
- PASS  bouncing right sonar is flagged by the noise filter
- PASS  go to the cup: arrived: cup 22 cm in front of me

## Scenarios

### drive_30cm

*forward 30cm, encoders calibrated (left motor 8 % weak, battery 85 %)*

- Ended by: encoders reached the distance at t = 3.74 s. The robot centre really travelled **28.6 cm** of 30 cm (error -1.4 cm).
- The further wheel rolled 30.1 cm; coasting after the motors stopped added 0.43 cm.
- Heading drifted **14.2 deg** (the left motor is weaker and the program does not steer while driving).
- The robot's own estimate of where it is: 0.1 cm from the truth at the end.

Event log:

```
  0.50 s  > forward 30cm  ->  Forward (encoders)
  3.74 s  Drive done: 29.6 cm (encoders)
```

Graphs: `media/digital_twin/graphs/drive_30cm.png` - animation: `media/digital_twin/animations/drive_30cm.gif` - data: `data/drive_30cm.csv`

### drive_30cm_timed

*forward 30cm, NO encoder calibration: timed (same motors)*

- Ended by: time at t = 2.90 s. The robot centre really travelled **21.1 cm** of 30 cm (error -8.9 cm).
- The further wheel rolled 22.2 cm; coasting after the motors stopped added 0.43 cm.
- Heading drifted **10.5 deg** (the left motor is weaker and the program does not steer while driving).
- The robot's own estimate of where it is: 8.9 cm from the truth at the end.

Event log:

```
  0.50 s  > forward 30cm  ->  Forward (timed drive)
  2.90 s  Move done
```

Graphs: `media/digital_twin/graphs/drive_30cm_timed.png` - animation: `media/digital_twin/animations/drive_30cm_timed.gif` - data: `data/drive_30cm_timed.csv`

### turn_90

*turn 90, measured by the gyro (battery 75 %)*

- Ended by: gyro reached the angle at t = 1.72 s. Really turned **91.1 deg** of 90 (error +1.1 deg).
- Gyro yaw at the end: 91.3 deg (true heading 91.1 deg).

Event log:

```
  0.50 s  > turn 90  ->  Turn left (gyro)
  1.72 s  Turn done: 88 deg (gyro)
```

Graphs: `media/digital_twin/graphs/turn_90.png` - animation: `media/digital_twin/animations/turn_90.gif` - data: `data/turn_90.csv`

### turn_90_timed

*turn 90, NO IMU: timed from the motor model (battery 75 %)*

- Ended by: time at t = 1.26 s. Really turned **55.9 deg** of 90 (error -34.1 deg).
- Gyro yaw at the end: 56.0 deg (true heading 55.9 deg).

Event log:

```
  0.50 s  > turn 90  ->  Turn left (timed turn)
  1.26 s  Move done
```

Graphs: `media/digital_twin/graphs/turn_90_timed.png` - animation: `media/digital_twin/animations/turn_90_timed.gif` - data: `data/turn_90_timed.csv`

### obstacle_stop

*forward 4 s at the book (6 % stray echoes), then forward again, then back 5cm*

- Stopped by the front sonar at t = 1.58 s with the filtered reading at 19.6 cm; after coasting the real gap to the book was **17.0 cm** (limit 20 cm).
- The front sonar was pinged every 144 ms on average (one sonar at a time; sonars with no echo wait ~38 ms each).
- 4 of 48 front pings were stray echoes (> 10 cm off); after the median of 3, 1 short spike(s) still reached the safety rule.
- Second `forward` was refused: Not moving: front obstacle at 17 cm
- `back 5cm` then moved 5.1 cm away.
- Collision: no.

Event log:

```
  0.50 s  > forward 4  ->  Forward (time)
  1.58 s  STOPPED: front obstacle at 20 cm
  4.00 s  > forward 1  ->  Not moving: front obstacle at 17 cm
  5.00 s  > back 5cm  ->  Backward (encoders)
  5.48 s  Drive done: 4.6 cm (encoders)
```

Graphs: `media/digital_twin/graphs/obstacle_stop.png` - animation: `media/digital_twin/animations/obstacle_stop.gif` - data: `data/obstacle_stop.csv`

### edge_stop

*forward 5 s towards the right desk edge*

- The front IR first saw no desk at t = 4.26 s; the debounced reading stopped the move at t = 4.28 s (20 ms later).
- Final position: robot centre **7.2 cm** before the edge, front of the body 0.3 cm over it.
- Fell off: no.

Event log:

```
  0.50 s  > forward 5  ->  Forward (time)
  4.28 s  STOPPED: front edge detected
```

Graphs: `media/digital_twin/graphs/edge_stop.png` - animation: `media/digital_twin/animations/edge_stop.gif` - data: `data/edge_stop.csv`

### stuck_wheel

*forward 30cm, the left wheel jams at t = 1.0 s*

- The left wheel jammed at t = 1.00 s; the program stopped at t = 1.80 s (**0.80 s** later, STUCK_AFTER_S = 0.8).
- Meanwhile the robot pivoted **46 deg** on the jammed wheel and travelled 9.6 cm in all.

Event log:

```
  0.50 s  > forward 30cm  ->  Forward (encoders)
  1.80 s  STOPPED: left wheel stuck (motor on, encoder not turning)
```

Graphs: `media/digital_twin/graphs/stuck_wheel.png` - animation: `media/digital_twin/animations/stuck_wheel.gif` - data: `data/stuck_wheel.csv`

### face_user

*face me on: the person walks round the desk (camera person detection)*

- 4 turns toward the person. Each turn started 1.3-3.7 s after the person moved out of the +-10 deg band.
- The person was within +-10 deg for 58 % of the time after the first turn, and in the camera's view for 99 %.
- Largest bearing seen: 33 deg; final bearing -8 deg.
- Turn overshoot: +3.3, +3.0, +2.9, +2.5 deg (target vs real).

Event log:

```
  0.50 s  > face me on  ->  I'll keep facing you
  3.56 s  Turn done: 23 deg (gyro)
  5.76 s  Turn done: 18 deg (gyro)
 10.24 s  Turn done: 16 deg (gyro)
 14.82 s  Turn done: 25 deg (gyro)
```

Graphs: `media/digital_twin/graphs/face_user.png` - animation: `media/digital_twin/animations/face_user.gif` - data: `data/face_user.csv`

### go_to_cup

*go to the cup (76 cm away, out of view), then go home (left motor 5 % weak, encoder calibration 3 % off)*

- `go to the cup`: arrived: cup 22 cm in front of me at t = 15.1 s, using 4 turns and 2 drives.
- Real gap from the front sonar to the cup at arrival: **21.0 cm** (aim: NAV_STANDOFF_M = 22 cm).
- `go home`: arrived back where I started (2 cm off by its own estimate) at t = 22.8 s. Real distance from the start: **1.9 cm**.
- Largest error of the robot's own position estimate during the run: 1.3 cm (encoder calibration 3 % off).
- Objects on its map: bottle (14 sightings, 1 cm from the real one); keyboard (3 sightings, 7 cm from the real one); book (2 sightings, 3 cm from the real one); cup (27 sightings, 2 cm from the real one).

Event log:

```
  0.50 s  > go to the cup  ->  Going to cup
  1.96 s  Turn done: 39 deg (gyro)
  3.72 s  Turn done: 39 deg (gyro)
  5.48 s  Turn done: 39 deg (gyro)
  8.98 s  Drive done: 24.7 cm (encoders)
 10.56 s  Turn done: 18 deg (gyro)
 13.82 s  Drive done: 21.7 cm (encoders)
 15.12 s  Go to cup: arrived: cup 22 cm in front of me
 16.12 s  > go home  ->  Going to home
 17.84 s  Turn done: 174 deg (gyro)
 20.34 s  Drive done: 24.7 cm (encoders)
 22.50 s  Drive done: 20.7 cm (encoders)
 22.80 s  Go to home: arrived back where I started (2 cm off by its own estimate)
```

Graphs: `media/digital_twin/graphs/go_to_cup.png` - animation: `media/digital_twin/animations/go_to_cup.gif` - data: `data/go_to_cup.csv`

## Repeatability (Monte Carlo)

40 random robots: each motor 88-100 % strength, battery 70-100 %, coasting time constant 30-80 ms, dead zone 5-12 %, encoder calibration error 2 % (1 sigma).

| method | mean error | spread (1 sd) | worst low | worst high |
| --- | --- | --- | --- | --- |
| drive: encoders | -0.9 cm | 0.7 cm | -2.4 cm | +0.5 cm |
| drive: timed | -9.6 cm | 2.7 cm | -14.4 cm | -5.0 cm |
| turn: gyro | +2.4 deg | 1.4 deg | -0.4 deg | +5.6 deg |
| turn: timed | -29.3 deg | 8.2 deg | -44.9 deg | -14.1 deg |

- Heading drift during `forward 30cm` (no steering correction): mean +1.8 deg, worst 19.2 deg.

## Lead tuning

- `DRIVE_LEAD_M`: in the code 0.5 cm. The further wheel lands closest to 30 cm with **0.75 cm** (its error +0.13 cm at the code value, -0.12 cm at the best).
- The robot centre lands closest to 30 cm with 0.00 cm (it is shorter than the further wheel whenever the motors differ).
- `IMU_TURN_LEAD_DEG`: in the code 3 deg. `turn 90` lands closest to 90 deg with **5 deg** (error +1.8 deg at the code value).
- Both depend on how far the real robot coasts, which the twin can only assume (30-80 ms). Measure on the robot before changing the code.

## Stopping vs speed

| speed | real gap to the book (limit 20 cm) | centre to the desk edge | body over the edge | fell |
| --- | --- | --- | --- | --- |
| 0.3 | 17.6 cm | 7.5 cm | 0.0 cm | no |
| 0.4 | 17.4 cm | 7.3 cm | 0.2 cm | no |
| 0.5 | 17.0 cm | 7.2 cm | 0.3 cm | no |
| 0.6 | 16.1 cm | 6.9 cm | 0.6 cm | no |
| 0.7 | 16.4 cm | 6.7 cm | 0.8 cm | no |
| 0.8 | 14.3 cm | 6.4 cm | 1.1 cm | no |
| 0.9 | 15.4 cm | 6.1 cm | 1.4 cm | no |
| 1.0 | 13.7 cm | 6.2 cm | 1.3 cm | no |
