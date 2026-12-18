# Digital twin (MATLAB)

MATLAB models of the desk robot. They need base MATLAB R2021a or newer (tested on R2026b), with no toolboxes.

There are two twins:

| Twin | Models | Run | Results |
| --- | --- | --- | --- |
| **Simplified-program twin** (26 Nov 2026) | `legacy/simplified_code.py`: the one-file program the robot runs now | `run_simplified_twin` | `outputs/` |
| PID twin (older) | `run_prototype`'s companion: heading, turn-rate and yaw PID loops | `run_twin` | `results/` |

The simplified program has **no PID loops**. It drives open loop and ends each move on a measurement: a turn
when the gyro has turned far enough, a drive when the encoders have rolled far enough. The older twin's PID
scenarios therefore do not describe the robot any more. It is kept unchanged (`twin_*.m`) for `run_prototype`.

- What the graphs and numbers mean: **[docs/interpretation.md](docs/interpretation.md)**
- The numbers from the latest run: `outputs/observations.md`

## Running it

```matlab
cd digital_twin
run_simplified_twin                              % everything: about 6 minutes on the dev laptop
run_simplified_twin(struct('animations', false)) % no GIFs: about 4 minutes
run_simplified_twin(struct('trials', 10))        % fewer random robots in the studies
```

Without opening the desktop app: `matlab -batch "cd digital_twin; run_simplified_twin"`.

One scenario on its own:

```matlab
[sc, p] = sc_scenario('go_to_cup');   % or: sc_scenario('list')
L = sc_simulate(sc, p);
sc_plot(L)                            % four graphs
sc_animate(L, '', struct('show', true, 'speed', 2))   % play it in a window
L.events                              % what the program printed, with times
```

Change something and see what happens, for example a weaker battery:

```matlab
[sc, p] = sc_scenario('turn_90'); p.battery = 0.6; L = sc_simulate(sc, p); L.moves.turned
```

## What `run_simplified_twin` writes to `outputs/` and `media/digital_twin/`

All files are replaced on every run. The figures (`graphs/`, `animations/`) go to `media/digital_twin/` at the top of the
repository, with the repository's other figures; the rest goes to `outputs/`.

| File | Contents |
| --- | --- |
| `observations.md` | Self-test results, every scenario's measured numbers and event log, the studies' tables |
| `summary.csv` | One row per scenario: what happened, its key number, final pose, estimate error |
| `graphs/<scenario>.png` | Four graphs per scenario (see below) |
| `graphs/overview.png` | Every scenario's path on one page |
| `graphs/montecarlo.png` | Repeatability over 40 random robots: drive and turn errors, with and without the sensor that ends the move |
| `graphs/lead_tuning.png` | End error against `DRIVE_LEAD_M` and `IMU_TURN_LEAD_DEG` |
| `graphs/stopping_vs_speed.png` | Where the robot ends up after an obstacle stop and an edge stop, at speeds 0.3 to 1.0 |
| `animations/<scenario>.gif` | The run from above, with the key signal and the program's state beside it |
| `data/<scenario>.csv` | The 50 Hz log: real and estimated pose, motors, wheel speeds, gyro, filtered sonars and IR, encoders |
| `data/<scenario>_events.txt` | The commands typed and what the program said, with times |
| `data/montecarlo.csv`, `lead_tuning.csv`, `stopping_vs_speed.csv` | The studies' raw numbers |

## Scenarios

The desk is the program's own simulated desk (`SimHardware`): 1.6 x 1.2 m, origin in the middle, every side a drop,
with a book, teddy bear, keyboard, cup and bottle. Commands are typed at set times, as a person would type them.

| Scenario | Commands | What it shows |
| --- | --- | --- |
| `drive_30cm` | `forward 30cm`, left motor 8 % weak, battery 85 % | Encoder-measured drive: distance error, heading drift (no steering) |
| `drive_30cm_timed` | the same, no encoder calibration | Timed drive: how far it really gets |
| `turn_90` | `turn 90`, battery 75 % | Gyro-measured turn and `IMU_TURN_LEAD_DEG` |
| `turn_90_timed` | the same, no IMU | Timed turn on a weak battery |
| `obstacle_stop` | `forward 4` at the book, 6 % stray echoes; `forward 1`; `back 5cm` | Front sonar stop, median of 3, START_MARGIN refusal, reversing away |
| `edge_stop` | `forward 5` towards the right edge | IR debounce and how close to the drop it stops |
| `stuck_wheel` | `forward 30cm`, left wheel jams at 1.0 s | Stuck-wheel detection (encoder not turning) |
| `face_user` | `face me on`, the person walks round the desk | `People._keep_facing_step`: confirm, quiet time, gyro turns |
| `go_to_cup` | `go to the cup`, then `go home`; 5 % weak motor, encoders 3 % off | `Navigator`: scan, face, 25 cm legs, standoff, odometry drift |

## How it works (implementation)

### Files

| File | Role |
| --- | --- |
| `run_simplified_twin.m` | Entry point: self-test, scenarios, graphs, GIFs, data, studies, observations |
| `sc_params.m` | Parameters. Reads the program's constants **from the Python source** each run |
| `sc_world.m` | The desk and objects, read from `SimHardware.DESK` / `OBJECTS` in the program |
| `sc_scenario.m` | The 9 scenarios (start pose, commands, faults, parameter changes) |
| `sc_simulate.m` | The simulator: physics + sensors + the program's control logic |
| `sc_ray.m` | Sonar ray against the object boxes (slab method) |
| `sc_plot.m`, `sc_draw_desk.m`, `sc_style.m` | Scenario graphs, desk drawing, colours |
| `sc_animate.m` | GIF animations |
| `sc_studies.m`, `sc_plot_studies.m` | Monte Carlo, lead sweeps, stopping vs speed, and their graphs |
| `sc_observations.m` | Measures each run and writes `observations.md` and `summary.csv` |
| `sc_selftest.m` | 13 checks that must pass before results are saved |

### Following the code

`sc_params` reads 55 constants from `legacy/simplified_code.py` with a regular expression per name
(`^NAME = <number>`), plus `FILTER_TO_EDGE, FILTER_TO_FLOOR`, the scanner's `GAP` and `ECHO_TIMEOUT` and the
simulated encoder resolution. When the program changes a value (for example `STOP_DISTANCE` or
`IMU_TURN_LEAD_DEG`), the next twin run uses it. A constant that is not found keeps the default in `sc_params.m`
(the 26 Nov 2026 value), and `p.fromCode` lists what was found. `observations.md` reports the count. Logic
changes (a new rule, a new state) still have to be ported by hand into `sc_simulate.m`.

### What is ported from the program (`sc_simulate.m`)

Nested functions keep the program's names:

- **Control loop** (`Robot._loop_inner`, `LOOP_HZ` = 50 Hz). Every tick, in the program's order: sonar values
  through the noise filter, IR through its debounce, encoder counts, gyro heading change, stuck-wheel check,
  odometry, then end the move when the gyro has turned `angle - IMU_TURN_LEAD_DEG`, the further wheel has
  rolled `distance - DRIVE_LEAD_M`, or the time is up. Then `why_unsafe`, then motors = direction sign x speed.
- **Starting a move** (`Robot.start`): `why_unsafe` with `START_MARGIN`; gyro turns and encoder drives get twice
  the estimated time + 0.5 s as a backstop; without an IMU / calibration the move is timed from the program's
  motor model (`WHEEL_SPEED_AT_FULL`, `TRACK_WIDTH`).
- **Safety rules** (`why_unsafe`): front/rear IR and front/rear sonar <= 20 cm for drives; both IR and the side
  sonars <= 8 cm for turns; a sonar with no reading blocks.
- **Sonar scanner** (`SonarScanner`): one sonar at a time in the program's order (right, rear, left, front).
  Each ping is busy for the echo time (or about 38 ms when nothing is in range), then `GAP` = 15 ms of silence.
  The value is the median of the last 3 readings (the closer of 2, a lone first reading, else none).
- **Noise filter** (`_SonarFilter`, `_FloorFilter`): bounce detector, so a jumping sonar reports its closest recent
  reading; IR "no desk" is believed after 2 ticks and "desk again" after 5, and flicker counts as no desk.
- **IMU** (`Imu`): yaw from the gyro minus the estimated bias. While the motors are off and the robot is still
  for 0.5 s, the bias is learnt (`IMU_BIAS_ALPHA`) and the heading is held.
- **Odometry** (`Robot._odometry`): distance from the encoders with the (possibly wrong) calibration, heading
  from the gyro; without a calibration, from the motor commands.
- **Stuck wheel** (`_which_stuck`): a wheel told >= 0.2 whose encoder moves fewer than 2 counts in 0.8 s.
- **Commands** (`_execute`, movement part): `forward/back` with seconds or `cm/mm/m`, `left/right` with seconds or
  `deg`, `turn <deg>`, `spin`, `stop`, `speed`, `go to <thing>`, `go home`, `face me [on|off]`.
- **Face me** (`People._keep_facing_step`, 4 Hz): waits `FACE_USER_QUIET_S` after a person's command, ignores
  pictures taken during its own turn, re-aims when the person is more than 10 deg off for 0.6 s, with
  `turn <bearing>`. A missed detection is bridged for `USER_MEMORY_S`.
- **Navigator** (`Navigator._go`), as a state machine because the program's version is a thread that sleeps:
  look `NAV_LOOK_S`, turn `NAV_SCAN_DEG` up to 10 times, face the target when more than 8 deg off, drive at most
  `NAV_LEG_M`, look again, stop `NAV_STANDOFF_M` in front of the object, give up after 14 legs. A user command
  cancels it. `go home` drives back to where the map started.
- **Objects on the map** (`_update_objects`, `locate_detection`, `ObjectMap`), simplified: range from the front sonar
  when within 10 deg, else from the ground plane; no updates while turning or from pictures taken within 0.3 s
  of a turn; sightings merged by label and distance with a Kalman update; an object counts as known after 2
  sightings (the program uses log-odds).

### The twin's own physical model (not in the program)

These are assumptions, set in `sc_params.m` (marked "model") and changed per scenario:

| Part | Model | Default |
| --- | --- | --- |
| Physics step | Euler, midpoint heading | 2 ms |
| Wheels | first-order lag towards the command | 80 ms driven, 50 ms coasting after the motors stop |
| Dead zone | PWM below this does not move the wheel | 8 % |
| Motor mismatch, battery | strength per motor, x battery | 1.0, 1.0 (scenarios change them) |
| Sonar | 3 rays across a +-7.5 deg beam, noise 4 mm, optional stray echoes | |
| Gyro | true bias 0.006 rad/s, start-up calibration leaves 0.0015 rad/s (1 sigma), noise 0.002 rad/s | the program's simulated IMU |
| Encoders | 360 counts per turn of a 65 mm wheel (0.57 mm per count), optional calibration error | |
| Camera | a picture every `DETECT_PERIOD_S`, result 0.2 s later, 1 deg bearing noise, 8 % missed detections, 70 % missed while turning fast | |
| Collisions | the body (7.5 cm radius) cannot enter an object; the run ends if the centre leaves the desk | |

### Studies (`sc_studies.m`)

- **Monte Carlo**: 40 random robots (each motor 88-100 %, battery 70-100 %, coasting 30-80 ms, drive lag
  60-100 ms, dead zone 5-12 %, encoder calibration error 2 %). Each one runs `forward 30cm` and `turn 90`, with and
  without the sensor that ends the move.
- **Lead tuning**: `DRIVE_LEAD_M` 0-2 cm and `IMU_TURN_LEAD_DEG` 0-10 deg, 10 random robots per value. The best value
  is where the mean end error is closest to zero.
- **Stopping vs speed**: the obstacle and edge scenarios at speeds 0.3-1.0.

### Animations (`sc_animate.m`)

On the development laptop, rendering a frame with MATLAB graphics (`print`, `getframe`) took 3.7-11 s, which is
too slow for hundreds of frames. So MATLAB renders the still parts once (desk, objects, the signal plot), and each
frame's moving parts are drawn straight into the image array: convex polygons by an edge-sign test, path dots,
and text from a 9 pt Consolas font rendered once. Only the pixels that differ from the background are matched
to the GIF colour map again (256 colours: the background's most common colours, every drawing colour, and
those colours blended at the transparencies used). This takes about 0.3 s per frame plus about 25 s per GIF.

### Self-test (`sc_selftest.m`)

The checks: constants and desk read from the program; equal motors drive straight; `forward 30cm` lands within
1.5 cm; top speed = speed x `WHEEL_SPEED_AT_FULL`; `turn 90` by gyro within 6 deg (left = +); the front obstacle
stops a drive; `START_MARGIN` refuses a restart; the book is never touched; the edge stops the robot before it falls;
the stuck wheel is found within `STUCK_AFTER_S` + 0.1 s; a bouncing sonar is flagged; `go to the cup` arrives.

## Limits

- Kinematic model: no wheel slip, no skidding in turns, no battery discharge during a run, no motor heating.
- Coasting, lag and dead zone are assumptions: measure them on the robot (a slow-motion video of a stop is
  enough) and put them in `sc_params.m` before trusting the lead-tuning numbers.
- Not modelled: lift and tilt detection, the touch pad, bump detection (IMU shock), SLAM scan matching, the
  OLED, the assistant and everything that does not move the robot. Camera detections come from geometry, not from
  pictures, and the person is invisible to the sonars.
- The obstacle map's log-odds existence and fading are reduced to "known after 2 sightings".

## The older PID twin

Kept for `run_prototype` (unchanged, `twin_*.m`): `run_twin` checks itself, runs `straight`, `turn90`,
`face_user` and `obstacle` with and without control, and saves graphs, GIFs and CSV to `results/latest` (the last
5 runs are kept as `results/run_<date>_<time>`). `twin_compare` replays a real `outputs/*/telemetry.csv`,
`twin_live(url)` follows the live robot, `twin_tune` searches yaw gains. `twin_params` loads
`../data/calibration.json` when there is one.
