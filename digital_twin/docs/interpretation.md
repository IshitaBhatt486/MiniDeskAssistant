# Reading the digital twin's results

What each graph, animation and number in `digital_twin/outputs/` and `media/digital_twin/` shows, what it means for the robot, and what
to change. The numbers below are from the run of 26 Nov 2026 (`outputs/observations.md` has the current ones;
the scenarios use fixed random seeds, so a run without code changes gives the same numbers).

The twin models `legacy/simplified_code.py`: its control loop, safety rules, sensor filtering and behaviours are
ported, and a physical model supplies what the program cannot know (motor lag, coasting, dead zone, weak motors and
battery, sensor noise). How it works: [../README.md](../README.md).

**Read every result as "if the real robot behaves like the model, then ...".** The program's logic is exact. The
coasting time, dead zone and motor lag are assumptions until they are measured on the robot (see "Limits" at the end).

## Common to every scenario graph

Each `graphs/<scenario>.png` has four tiles. The first is always **Path on the desk (top view)**:

- Beige area: the desk (1.6 x 1.2 m, the program's simulated desk). The dashed red border is the edge, a drop
  on every side. Lilac boxes: the book, teddy bear, keyboard, cup and bottle.
- **Blue line**: where the robot really went. **Orange dashed line**: where the robot *thinks* it went (its pose
  estimate from encoders + gyro). When the two lines overlap, the robot knows where it is.
- Circle and black stick: the robot's body and heading at the end. Open circle: the start.
- Violet x: an object as the robot placed it on its map from the camera (only after 2 sightings).

Red vertical lines in the time plots mark a safety stop, labelled with the program's own reason.

## Every animation

`animations/<scenario>.gif` replays the run from above (real time, or 2x where noted):

- Grey disc with two black wheels: the robot; orange stick: its heading.
- Four translucent fans: the sonar beams (front, left, right, rear), as long as the reading the safety rules use
  (cut at 60 cm). A fan turns **red** when it is inside its stop distance (20 cm front/rear, 8 cm sides).
- Two dots on the body's axis: the IR edge sensors. **Green** = desk under it, **red** = no desk.
- Yellow wedge (face and navigation scenarios): what the camera can see (62 deg).
- Blue dots: real path. Orange dots and the orange ring: the robot's own estimate of its path and position. A gap
  between the grey disc and the orange ring is the robot being wrong about where it is.
- Right side: the scenario's key signal with a moving cursor, and the program's state as text: the move and its
  motor commands, the four sonars, the IR sensors, real vs estimated pose, the navigator step or "face me" state,
  and the last thing the program printed.

---

## drive_30cm: `forward 30cm` with calibrated encoders

Setup: left motor 8 % weaker than the right, battery at 85 %.

![drive_30cm](../../media/digital_twin/graphs/drive_30cm.png)

- **Distance tile.** The aqua line is the wheel that rolled further, measured by its encoder. The program stops
  when it reaches 30 cm - `DRIVE_LEAD_M` (0.5 cm), and coasting adds 0.43 cm, so that wheel ends at **30.1 cm**:
  on target. The blue line is the robot's centre, which ends at **28.6 cm**. The program ends on the *further*
  wheel on purpose (a dead encoder can then never make it overshoot). With unequal motors the slower wheel, and so
  the centre, falls short by half the difference between the wheels.
- **Wheel speeds tile.** Dotted: what the program's motor model assumes (12.5 cm/s at speed 0.5). Solid: what the
  wheels do: 9.4 cm/s right and 8.4 cm/s left (battery, dead zone, weak motor). They take ~0.2 s to reach speed
  and ~0.15 s to stop. With encoders this does not matter, because the move ends on distance, not on time.
- **Heading drift tile.** The robot turns **14.2 deg** during a 30 cm drive. The program drives open loop (both
  motors at the same command) and does not steer, so any motor difference becomes a curve. The orange line (gyro)
  follows the real heading, so the robot *knows* it curved (its position estimate is 0.1 cm from the truth), but it
  does nothing about it.

**What it means:** distance with encoders is good to about 1-2 cm. The bigger problem is direction: 8 % motor
mismatch gives ~14 deg per 30 cm, which is 7 cm sideways after 30 cm.
**What to change:** steer during drives (keep the gyro heading of the start: `left = speed x (1 - k x error)`,
`right = speed x (1 + k x error)`), or trim the weaker motor with a per-motor gain from a calibration run.

## drive_30cm_timed: the same without encoder calibration

![drive_30cm_timed](../../media/digital_twin/graphs/drive_30cm_timed.png)

- Without a calibration the program drives for `distance / (speed x 0.25 m/s)` = 2.4 s. The real wheels are slower
  than that model, so the robot covers only **21.1 cm** of 30 cm (-30 %).
- Worse, the robot's own estimate uses the same motor model, so it *believes* it went 30 cm: its estimate ends
  **8.9 cm** from the truth (the orange dashed line runs ahead of the blue one). The map, `go home` and
  `go to` all build on this estimate.

**What it means:** an uncalibrated robot is wrong about distance and about where it is, both by about a third.
**What to change:** run `calibrate` once per robot (and after changing wheels or tyres).

## turn_90: `turn 90` measured by the gyro

Setup: battery at 75 %.

![turn_90](../../media/digital_twin/graphs/turn_90.png)

- **Heading tile.** The gyro (aqua dashed) and the real heading (blue) lie on top of each other. The motors stop
  when the gyro reaches 87 deg (90 - `IMU_TURN_LEAD_DEG`), and the robot coasts on to **91.1 deg**.
- **Turn rate tile.** The robot really turns at 76 deg/s, but the program's motor model assumes 119 deg/s. A gyro
  turn does not care: it ends on the measured angle, whatever the speed.

**What it means:** gyro turns are accurate to about a degree even with a weak battery.

## turn_90_timed: the same without an IMU

![turn_90_timed](../../media/digital_twin/graphs/turn_90_timed.png)

- The turn is timed from the motor model (0.75 s at the assumed 119 deg/s), but on this battery the robot only
  manages 76 deg/s, and it also needs time to speed up. It turns **55.9 deg** instead of 90 (-34 deg).

**What it means:** without the IMU, turn angles depend on the battery and the floor. `go to`, `face me` and the
dance all rely on turns, so keep the IMU working (the program falls back to timing when it fails).

## obstacle_stop: driving at the book

Setup: `forward 4` straight at the book (35 cm ahead), with 6 % of sonar pings made stray echoes. Then
`forward 1` again, then `back 5cm`.

![obstacle_stop](../../media/digital_twin/graphs/obstacle_stop.png)

- **Front sonar tile.** Grey dots: single pings. Black: the true distance. Blue: what the safety rule uses (median
  of the last 3 pings, then the noise filter). The blue line is a staircase that lags the black line:
  - The sonars ping **one at a time** (right, rear, left, front) to stop them hearing each other's echoes. A sonar
    that sees nothing waits for the HC-SR04's ~38 ms "no echo" pulse, so a full cycle takes ~145 ms. The front
    sonar therefore gets a new reading only about **7 times a second**.
  - The median of 3 needs 2 new readings to follow a change, so the value lags by up to ~0.3 s.
- The rule fired when the filtered value reached 19.6 cm, but by then, plus 0.56 cm of coasting, the real gap
  was **17.0 cm**: about 3 cm inside the 20 cm limit. (At this speed 0.3 s of lag is 3.4 cm.)
- **Stray echoes.** 4 of the 48 front pings were stray. The median removed them except once, at ~3.3 s, when 2 stray
  pings landed in the same 3-ping window. The value jumped to 67 cm for one cycle. Here the robot was standing
  still, so nothing happened. During an approach, an upward spike like this delays the stop by one cycle (about
  1-2 cm), and a downward one causes a false stop. Neither is dangerous, but it shows the median's limit.
- **START_MARGIN.** At 4.0 s, `forward 1` is refused ("Not moving: front obstacle at 17 cm"), because a move needs
  more than 20 + 3 cm to *start*. This is the rule that stops start-stop chatter at the limit. `back 5cm` then works,
  checked by the rear sonar, and moves 5.1 cm.
- **All four sonars tile.** The right sonar reads 40 cm: the keyboard. The left and rear read 200 cm (nothing in
  range); their short dips are stray echoes.

**What it means:** the 20 cm limit is really a ~17 cm limit at the default speed, and less when faster (see
`stopping_vs_speed`). The book was never touched.
**What to change (if 17 cm is too close):** raise `STOP_DISTANCE` to ~0.23 m to really stop at 20 cm, or ping the
front sonar more often than the others (for example front, right, front, rear, front, left), which halves its lag.

## edge_stop: driving towards the edge of the desk

![edge_stop](../../media/digital_twin/graphs/edge_stop.png)

- **Distance tile.** Blue: robot centre to the edge; aqua: the front IR sensor (8 cm ahead of the centre) to the
  edge; orange dashed: the front of the body (7.5 cm radius) to the edge. The IR passes the edge at 4.26 s.
- **Front IR tile** (zoomed on the moment): grey is the raw sensor, blue is after the debounce. "No desk" is
  believed after 2 ticks (`FILTER_TO_EDGE`), here 20 ms after the first dark reading. The motors stop then.
- The robot ends with its **centre 7.2 cm before the edge** and the front of the body 0.3 cm over it. The wheels are
  at the centre, so it stands safely: the body may overhang the edge slightly, but the robot cannot tip.

**What it means:** the edge rule has a ~7 cm safety margin at speed 0.5, set almost entirely by where the IR sensor
is mounted (8 cm ahead). Debounce and coasting cost about 1 cm.

## stuck_wheel: the left wheel jams during `forward 30cm`

![stuck_wheel](../../media/digital_twin/graphs/stuck_wheel.png)

- **Encoder tile.** At 1.0 s the left encoder (blue) stops counting while the right one (orange) keeps going. The
  program declares "left wheel stuck" after exactly `STUCK_AFTER_S` = **0.80 s** and stops.
- **Heading tile.** During those 0.8 s the right wheel keeps pushing, so the robot pivots **46 deg** around the
  jammed wheel before it is stopped. On a crowded desk that swing could knock something over.

**What it means:** stuck detection works, but it is slow compared with what the robot does in the meantime.
**What to change:** stop sooner when one encoder stops while the *other* keeps counting (a jam, not a stall): that
is clear after ~0.2 s. Or lower `STUCK_AFTER_S` to ~0.4 s (check on the robot that starting from rest does not
trigger it).

## face_user: `face me on` while the person walks round the desk

The person starts 1.3 m away, 25 deg to the robot's right, walks to 67 deg right (3-7 s), waits, then walks to
109 deg right (11-15 s). The camera reports a person every 0.3 s, 0.2 s after the picture was taken.

![face_user](../../media/digital_twin/graphs/face_user.png)

- **Bearing tile.** Blue: where the person is relative to the robot's nose. Aqua band: "facing you" (+-10 deg).
  Orange lines: the robot turns. Dotted: the camera's edge (+-31 deg).
- The first turn comes 2.8 s after `face me on`: the program waits 2 s after any command from a person
  (`FACE_USER_QUIET_S`), and the person must be off by more than 10 deg for 0.6 s (`FACE_USER_CONFIRM_S`).
- While the person walks, the robot follows in **steps**: 4 turns of 18-27 deg. Between steps the bearing grows
  back to ~25 deg. At 14.5 s it reached **33 deg, just past the camera's edge**. Had the person walked a little
  faster, the robot would have lost them ("can't see you") and stayed put: it does not search.
- **Heading tile.** The robot's heading (blue) follows the person's direction (pink dashed) as a staircase.
- **State tile.** The program's state over time: *waiting (busy)* during the quiet time and the turns, *settling*
  after each turn (it ignores pictures taken during its own turn plus 0.3 s), *off target* while the 0.6 s
  confirmation runs, *facing you* when within 10 deg.
- Each turn overshoots by ~3 deg (coasting, as in `turn_90`).

**What it means:** "face me" is good for a person who sits still or moves now and then (it ends within 8 deg).
A person who walks stays off-centre by 10-30 deg (within +-10 deg only 58 % of the time) and can leave the
picture. **What to change (if following matters):** shorter `FACE_USER_CONFIRM_S` while the bearing keeps growing,
turning by the bearing plus a little extra in the direction of motion, or a "look for them" turn after
"can't see you".

## go_to_cup: `go to the cup`, then `go home`

Setup: the robot starts left of centre facing away from the cup (76 cm away, outside the camera's view), with a
5 % weak left motor and an encoder calibration that is 3 % off.

![go_to_cup](../../media/digital_twin/graphs/go_to_cup.png)

- **Where the cup is tile.** The cup's bearing starts at 120 deg (behind-left). The navigator looks for 1 s, turns
  40 deg, and repeats: 120 -> 80 -> 37 deg. 37 deg is still outside the 31 deg half view (yellow band), so it takes
  a third scan turn, which brings the cup to -8 deg. Within `NAV_FACE_DEG` (8 deg), it drives a 25 cm leg. The weak
  left motor curves that leg and the angle to the cup grows as it gets closer, so the bearing reaches -20 deg. It
  turns 18 deg to face the cup, drives the last 22 cm and arrives at 15.1 s: **4 turns, 2 drives**.
- It stopped with the front sonar **21.0 cm** from the cup (aim `NAV_STANDOFF_M` = 22 cm), never touching it.
- `go home` turns ~180 deg and drives 2 legs back. It ends **1.9 cm** from where it really started.
- **Position error tile.** The robot's own position estimate drifts by ~3 % of each drive (0.7 cm on a 25 cm leg,
  1.3 cm at most) because the encoder calibration is 3 % off. On the way back the same scale error runs the other
  way and cancels: a scale error hurts one-way trips, not round trips.
- **Heading error tile.** Spikes of ~0.5 deg during turns: the pose is updated once per 20 ms tick, so it lags the
  turning robot by a tick (not a real error). Between turns ~0.2 deg: what is left of the gyro bias after
  calibration.
- **Map:** the cup was placed 2 cm from its true centre (27 sightings), the bottle 1 cm, the book 3 cm, the
  keyboard 7 cm (far away, so seen only by the camera's ground-plane range, which is less certain).

**What it means:** with a working IMU and encoders, "go to" is reliable on an open desk. Its limits are not in
this run but showed up while the scenario was being built: starting 10 cm from the bottle, the first turn was refused
("right obstacle at 10 cm": turns need 8 + 3 cm of side clearance). Starting near the teddy bear, the turns after the
first leg were refused the same way. The navigator does not plan around things, so it gives up with the reason.

## overview.png

All nine paths side by side, at the same scale: a quick check that every scenario did something sensible (no
robot left the desk, nothing went through an object).

---

## montecarlo.png: how repeatable are moves?

![montecarlo](../../media/digital_twin/graphs/montecarlo.png)

40 random robots, each with its own motor strengths (88-100 %), battery (70-100 %), coasting (30-80 ms), dead
zone (5-12 %) and encoder calibration error (2 %). Each dot is one robot; the black bar is the mean.

| | mean | spread (1 sd) | range |
| --- | --- | --- | --- |
| `forward 30cm`, encoders | -0.9 cm | 0.7 cm | -2.4 ... +0.5 cm |
| `forward 30cm`, timed | -9.6 cm | 2.7 cm | -14.4 ... -5.0 cm |
| `turn 90`, gyro | +2.4 deg | 1.4 deg | -0.4 ... +5.6 deg |
| `turn 90`, timed | -29.3 deg | 8.2 deg | -44.9 ... -14.1 deg |

- **Measured moves are ~10x more repeatable than timed ones.** Timed moves fall short (the program's motor model
  is optimistic) and scatter widely, because they inherit every battery and motor difference.
- Encoder drives are slightly short on average: the "further wheel" rule again (the centre lags when the motors
  differ).
- Gyro turns *overshoot* on average (+2.4 deg): the 3 deg lead is a little small for the coasting assumed.
- Heading drift during `forward 30cm`: mean +1.8 deg, but up to **19 deg** for a badly matched pair of motors.

## lead_tuning.png: are DRIVE_LEAD_M and IMU_TURN_LEAD_DEG right?

![lead_tuning](../../media/digital_twin/graphs/lead_tuning.png)

The program stops the motors a little early so that the robot coasts onto the target. Each point is the mean end
error over the 40 robots; the band is +-1 sd. The dashed line is the value in the code.

- **`DRIVE_LEAD_M` (left).** For the wheel the program measures (blue), 0.5 cm gives +0.13 cm and 0.75 cm gives
  -0.12 cm. **The code's 0.5 cm is right**: both values are well inside the spread. The robot centre (orange) is
  always ~1 cm shorter. That is motor mismatch, not coasting, and a larger lead would make it worse.
- **`IMU_TURN_LEAD_DEG` (right).** At the code's 3 deg, `turn 90` overshoots by +1.8 deg. The line crosses zero at
  **~5 deg**. The overshoot grows with turn speed, so it is larger at higher `speed` settings.

**What to change:** nothing yet for the drive lead. For turns, measure on the robot first: run `turn 90` ten times,
read the final heading from `imu`, and add the average overshoot to `IMU_TURN_LEAD_DEG`. If the robot coasts as
the model assumes, that will be ~5 deg.

## stopping_vs_speed.png: does going faster break the safety margins?

![stopping_vs_speed](../../media/digital_twin/graphs/stopping_vs_speed.png)

| speed | real gap to the book (limit 20 cm) | robot centre to the edge | body over the edge |
| --- | --- | --- | --- |
| 0.3 | 17.6 cm | 7.5 cm | 0.0 cm |
| 0.5 (default) | 17.0 cm | 7.2 cm | 0.3 cm |
| 0.8 | 14.3 cm | 6.4 cm | 1.1 cm |
| 1.0 | 13.7 cm | 6.2 cm | 1.3 cm |

- **Obstacles (left).** The faster the robot, the further it gets inside the 20 cm limit during the sonar's lag:
  ~3 cm at 0.5 and ~6 cm at full speed. The line is not smooth (0.8 is worse than 0.9) because it depends on where
  in the sonar's 145 ms cycle the limit is crossed. Expect +-1 cm from run to run.
- **Edge (right).** The robot never fell, at any speed: the IR sensor 8 cm ahead of the wheels leaves margin to
  spare. The front of the body overhangs the edge by up to 1.4 cm at high speed. That is harmless for balance, but
  a camera or bumper mounted at the very front would hang over the drop.

**What it means:** speed 0.5 keeps a comfortable margin. Above ~0.8, obstacles get within ~14 cm. That is still
no collision, but it is less room than the rest of the program assumes (`NAV_STANDOFF_M` is 22 cm).
**What to change (if faster speeds are wanted):** scale the stop distance with speed, or slow down as an obstacle
gets closer (already on the to-do list in `notes.txt`).

---

## The files beside the graphs

- `observations.md`: the self-test results, the numbers above for the current run, and each scenario's event log.
  The event log is exactly what the program would print (`> forward 30cm -> Forward (encoders)`, `STOPPED: ...`,
  `Turn done: 88 deg (gyro)`). Read it next to the graphs to see why something happened.
- `summary.csv`: one row per scenario (what happened, its key number, final pose, estimate error), for a
  spreadsheet or a report.
- `data/<scenario>.csv`: every 20 ms of the run: real and estimated pose, motor commands, real wheel speeds, gyro
  yaw, the four filtered sonars, both IR sensors, encoder counts, the person's bearing, the running move and any
  block reason. Use it to make your own plots.
- `data/montecarlo.csv`, `lead_tuning.csv`, `stopping_vs_speed.csv`: the raw numbers behind the three study graphs.

## Summary: what the twin says about the program

| | Verdict | Suggested change |
| --- | --- | --- |
| Encoder drives | Distance good to ~1-2 cm | None |
| Heading while driving | Drifts ~14 deg per 30 cm with 8 % motor mismatch; not corrected | Steer on the gyro during drives, or trim motor gains |
| Gyro turns | Within ~2 deg; overshoot +1.8 deg on average | `IMU_TURN_LEAD_DEG` ~5 after measuring on the robot |
| Timed moves (no calibration / no IMU) | 30 % short, very variable; the pose estimate is wrong too | Always calibrate; keep the IMU working |
| Obstacle stop | Ends ~3 cm inside 20 cm at speed 0.5, ~6 cm at full speed; never touched | `STOP_DISTANCE` 0.23, or ping the front sonar more often |
| Sonar filtering | Median removes single stray echoes; 2 in one window get through for one cycle | Optional: median of 5 for the front sonar |
| Edge stop | ~7 cm margin; never fell at any speed | None |
| Stuck wheel | Found after 0.8 s, by which time the robot has swung 46 deg | Compare the two encoders for a faster stop |
| Face me | Fine for a seated person; a walking person stays 10-30 deg off and can leave the view | Faster re-aim while the bearing grows; search when lost |
| Go to / go home | Arrives 21 cm from the cup, home within 2 cm on an open desk | Route planning, if objects are often in the way |

## Limits of these results

- **Coasting, motor lag and dead zone are assumed** (50 ms, 80 ms, 8 %). They set the overshoot of turns, the
  coasting after drives and part of the obstacle overshoot. Measuring them (a slow-motion phone video of a stop, or
  the encoder counts after `stop`) and putting them in `sc_params.m` turns these numbers into predictions.
- No wheel slip or skid: on a slippery desk, the encoders over-read and turns may overshoot more.
- The camera's detections come from geometry (with noise and misses), not from pictures: lighting, clutter and
  YOLO's real recall are not in the model.
- Lift, tilt, bump detection, the touch pad, SLAM and everything that does not move the robot are not modelled.
