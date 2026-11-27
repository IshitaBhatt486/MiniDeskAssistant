"""
calibrate.py - standalone motion calibration for simplified_code.py (27 Nov 2026).

Standalone: it drives the motors itself (gpiozero) and reads the encoders and the gyro itself (smbus2). It does
not import simplified_code.py, so copy just this file to the Pi next to simplified_code.py. Stop the main program
first (both can't own the GPIO pins).

    python3 calibrate.py          # on the Pi
    python3 calibrate.py --sim    # on the laptop: a simulated robot with realistic faults (see SimRobot)

Menu:
  1  forward/backward movement: enter the wheel diameter, a direction and a test distance. The robot drives it;
     you type how far it really went and how far it drifted sideways. It corrects
       - the wheel diameter (odometry): x actual / what the encoders measured
       - the distance scale (where it stops; coasting): x asked / what the encoders measured
         (without encoders: x asked / actual)
       - the left/right motor trims (straight driving) from the drift
     and drives again. Repeat until you are happy.
  2  angle: the robot turns a test angle; you type how far it really turned; it corrects the turn scale. Repeat.
  s  show the final values (and write them into simplified_code.py)      q  quit (shows them too)

The robot moves the way simplified_code.py moves it (same pins, speed, motors.json reversal, drive.json
forward/back swap, encoder distance or timed, gyro turns with the same early stop, the gyro read along "up" so
any IMU mounting works), and the corrections are applied the same way, so the numbers carry over.
It starts from the CALIBRATION block at the top of simplified_code.py (read as text, never imported) and ends by
printing that block with the final values (CAL_WHEEL_DIAMETER_M, CAL_LEFT/RIGHT_COUNTS_PER_REV, CAL_LEFT/RIGHT_SIGN,
CAL_TRACK_WIDTH_M, CAL_LEFT/RIGHT_TRIM, CAL_TURN_SCALE, CAL_DISTANCE_SCALE). It offers to write them into
simplified_code.py (a .bak copy is kept); otherwise paste them over the block yourself.

Checks it makes: an encoder counting backwards gets its sign fixed (saved), a dead encoder is left out, a move that
hit its time limit (encoders / gyro didn't see it) is reported and NOT used for a correction.

NO obstacle or desk-edge stops here: put it on the floor or hold a hand ready. Ctrl+C stops the motors.
"""
import argparse
import json
import math
import os
import random
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAIN = HERE / "simplified_code.py"          # the program whose CALIBRATION block this fills in
CAL_VARS = {                                # variable -> (where it lives here, format)
    "CAL_WHEEL_DIAMETER_M": ("cal", "wheel_diameter_m", "{:.5f}"),
    "CAL_LEFT_COUNTS_PER_REV": ("cal", "left_counts_per_rev", "{:.1f}"),
    "CAL_RIGHT_COUNTS_PER_REV": ("cal", "right_counts_per_rev", "{:.1f}"),
    "CAL_LEFT_SIGN": ("cal", "left_sign", "{:d}"),
    "CAL_RIGHT_SIGN": ("cal", "right_sign", "{:d}"),
    "CAL_TRACK_WIDTH_M": ("cal", "track_width_m", "{:.4f}"),
    "CAL_LEFT_TRIM": ("tune", "left_trim", "{:.4f}"),
    "CAL_RIGHT_TRIM": ("tune", "right_trim", "{:.4f}"),
    "CAL_TURN_SCALE": ("tune", "turn_scale", "{:.4f}"),
    "CAL_DISTANCE_SCALE": ("tune", "distance_scale", "{:.4f}"),
}

# Same numbers as simplified_code.py
LEFT_MOTOR = {"forward": 22, "backward": 23, "enable": 13}
RIGHT_MOTOR = {"forward": 27, "backward": 17, "enable": 12}
ENCODERS = {"left_a": 5, "left_b": 6, "right_a": 20, "right_b": 16}


def _invert_front_back():
    """INVERT_FRONT_BACK from simplified_code.py (read as text); False if it isn't there."""
    try:
        m = re.search(r"^INVERT_FRONT_BACK = (True|False)", (HERE / "simplified_code.py").read_text(encoding="utf-8"), re.M)
        return bool(m) and m.group(1) == "True"
    except OSError:
        return False


INVERT_FRONT_BACK = _invert_front_back()
if INVERT_FRONT_BACK:   # the same remap as simplified_code.py: the robot turned round
    LEFT_MOTOR, RIGHT_MOTOR = (
        {"forward": RIGHT_MOTOR["backward"], "backward": RIGHT_MOTOR["forward"], "enable": RIGHT_MOTOR["enable"]},
        {"forward": LEFT_MOTOR["backward"], "backward": LEFT_MOTOR["forward"], "enable": LEFT_MOTOR["enable"]})
    ENCODERS = {"left_a": ENCODERS["right_b"], "left_b": ENCODERS["right_a"],
                "right_a": ENCODERS["left_b"], "right_b": ENCODERS["left_a"]}
IMU_BUS, IMU_ADDRESS = 1, 0x68
SPEED = 0.5                  # simplified_code.py's default --speed
WHEEL_SPEED_AT_FULL = 0.25   # m/s of a wheel at 100 % PWM (timed moves)
TRACK_WIDTH = 0.12           # m between the wheels
DRIVE_LEAD_M = 0.005         # encoder moves end this early (the robot coasts the rest)
IMU_TURN_LEAD_DEG = 3.0      # gyro turns end this early
MAX_MOVE_S = 8.0
DEFAULT_COUNTS_PER_REV = 360.0
DEAD_COUNTS = 5              # fewer counts than this in a whole move: that encoder isn't working
TRIM_GAIN = 0.7              # apply 70 % of the computed trim change: motor speed isn't proportional to PWM
                             # (dead band), so the full change overshoots and the rounds swing side to side
TUNE_DEFAULT = {"left_trim": 1.0, "right_trim": 1.0, "turn_scale": 1.0, "distance_scale": 1.0}


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


# ----------------------------------------------------------------------------- hardware
class RealRobot:
    def __init__(self):
        from gpiozero import Motor
        self.left, self.right = Motor(**LEFT_MOTOR), Motor(**RIGHT_MOTOR)
        rev = read_json(HERE / "motors.json") or {}
        self.reversed = {"left": bool(rev.get("left")), "right": bool(rev.get("right"))}
        self.enc = None
        try:
            from gpiozero import RotaryEncoder
            self.enc = (RotaryEncoder(ENCODERS["left_a"], ENCODERS["left_b"], max_steps=0),
                        RotaryEncoder(ENCODERS["right_a"], ENCODERS["right_b"], max_steps=0))
        except Exception as exc:
            print(f"(no encoders: {exc} - distances are timed)")
        self.bus = None
        try:
            from smbus2 import SMBus
            self.bus = SMBus(IMU_BUS)
            self.bus.write_byte_data(IMU_ADDRESS, 0x6B, 0x80)     # reset
            time.sleep(0.1)
            self.bus.write_byte_data(IMU_ADDRESS, 0x6B, 0x01)     # wake, gyro clock
            self.bus.write_byte_data(IMU_ADDRESS, 0x1A, 0x03)     # low-pass ~44 Hz
            self.bus.write_byte_data(IMU_ADDRESS, 0x19, 9)        # 100 Hz
            self.bus.write_byte_data(IMU_ADDRESS, 0x1B, 0x08)     # gyro +-500 deg/s (65.5 per deg/s)
            self.bus.write_byte_data(IMU_ADDRESS, 0x1C, 0x08)     # accel +-4 g
            time.sleep(0.2)
            print("Measuring the gyro bias and which way is up - keep the robot still for 1.5 s ...")
            acc_sum, gyr_sum, n = [0.0] * 3, [0.0] * 3, 0
            t_end = time.monotonic() + 1.5
            while time.monotonic() < t_end:
                a, g = self._read()
                acc_sum = [s + x for s, x in zip(acc_sum, a)]
                gyr_sum = [s + x for s, x in zip(gyr_sum, g)]
                n += 1
                time.sleep(0.01)
            norm = math.sqrt(_dot(acc_sum, acc_sum)) or 1.0
            self.up = tuple(x / norm for x in acc_sum)         # gravity direction = the turn axis (any mounting)
            self.bias = tuple(x / n for x in gyr_sum)
        except Exception as exc:
            self.bus = None
            print(f"(no gyro: {exc} - turns are timed)")

    def _read(self):
        b = self.bus.read_i2c_block_data(IMU_ADDRESS, 0x3B, 14)
        v = [(b[i] << 8 | b[i + 1]) - (65536 if b[i] & 0x80 else 0) for i in range(0, 14, 2)]
        return tuple(x / 8192.0 for x in v[0:3]), tuple(x / 65.5 for x in v[4:7])   # g, deg/s

    def drive(self, left, right):
        for motor, v, side in ((self.left, left, "left"), (self.right, right, "right")):
            if self.reversed[side]:
                v = -v
            if v > 0:
                motor.forward(min(v, 1.0))
            elif v < 0:
                motor.backward(min(-v, 1.0))
            else:
                motor.stop()

    def counts(self):
        return (self.enc[0].steps, self.enc[1].steps) if self.enc else None

    def gyro_dps(self):
        """Turn rate about "up", deg/s (the sign depends on the mounting; turns use its size only)."""
        if not self.bus:
            return None
        _, g = self._read()
        return _dot(tuple(x - b for x, b in zip(g, self.bias)), self.up)

    def close(self):
        self.drive(0, 0)
        for d in (self.left, self.right) + (self.enc or ()):
            d.close()


class SimRobot:
    """A deliberately awkward robot, to check the corrections converge:
    true wheel 58.5 mm (you'll say 65), left encoder wired backwards, right motor 8 % stronger, a PWM dead band
    (below 15 % the motors don't turn; speed is not proportional to PWM) and ~0.12 s of coasting after every stop.
    The gyro reads the true turn rate (the real robot's "up" projection is what makes any mounting work)."""
    TRUE_D, CPR = 0.0585, 360.0

    def __init__(self):
        self.reversed = {"left": False, "right": False}
        self.cmd = (0.0, 0.0)
        self.vel = [0.0, 0.0]                # actual wheel speeds m/s (lag = coasting)
        self.c = [0.0, 0.0]
        self.x = self.y = self.th = 0.0      # TRUE pose (for the automatic test)
        self.t = time.monotonic()
        self.enc, self.bus = True, True

    @staticmethod
    def _speed(pwm, gain):
        mag = max(0.0, (abs(pwm) - 0.15) / 0.85) ** 1.3 * gain    # dead band + non-linear
        return math.copysign(mag * WHEEL_SPEED_AT_FULL * 1.15, pwm)

    def _step(self):
        now = time.monotonic()
        dt, self.t = min(0.05, now - self.t), now
        target = (self._speed(self.cmd[0], 1.0), self._speed(self.cmd[1], 1.08))
        k = min(1.0, dt / 0.12)
        for i in (0, 1):
            self.vel[i] += (target[i] - self.vel[i]) * k
        vl, vr = self.vel
        self.c[0] -= vl * dt / (math.pi * self.TRUE_D) * self.CPR          # left encoder backwards
        self.c[1] += vr * dt / (math.pi * self.TRUE_D) * self.CPR
        v, w = (vl + vr) / 2, (vr - vl) / TRACK_WIDTH
        self.x += v * math.cos(self.th) * dt
        self.y += v * math.sin(self.th) * dt
        self.th += w * dt
        self._w = w

    def drive(self, left, right):
        self._step()
        self.cmd = (left, right)

    def counts(self):
        self._step()
        return tuple(int(x) for x in self.c)

    def gyro_dps(self):
        self._step()
        return math.degrees(self._w) + random.gauss(0, 0.4)

    def close(self):
        pass


# ----------------------------------------------------------------------------- moves (as simplified_code.py)
class Mover:
    def __init__(self, hw, cal, tune, swap):
        self.hw, self.cal, self.tune, self.swap = hw, cal, tune, swap
        self.dead = set()                                        # encoders that didn't count

    def _motors(self, left, right):
        self.hw.drive(left * self.tune["left_trim"], right * self.tune["right_trim"])

    def _m_per_count(self, side):
        return math.pi * self.cal["wheel_diameter_m"] / self.cal[f"{side}_counts_per_rev"]

    def _rolled(self, c0, c):
        """Mean distance of the working wheels (sizes only, so a backwards encoder can't cancel the other)."""
        d = [abs(c[i] - c0[i]) * self._m_per_count(s) for i, s in enumerate(("left", "right")) if s not in self.dead]
        return sum(d) / len(d) if d else None

    def straight(self, cm, backward):
        """Drive cm the way a person's 'forward'/'back' does in simplified_code.py.
        Returns {"measured_m": encoder distance or None, "timed_out": bool, "wheels_m": (l, r) or None}."""
        if self.swap:
            backward = not backward
        sign = -1 if backward else 1
        dist = cm / 100 * self.tune["distance_scale"]
        timed = min(MAX_MOVE_S, dist / (SPEED * WHEEL_SPEED_AT_FULL))
        c0 = self.hw.counts()
        use_enc = c0 is not None and len(self.dead) < 2
        t0 = time.monotonic()
        timed_out = False
        self._motors(sign * SPEED, sign * SPEED)
        try:
            while True:
                time.sleep(0.005)
                el = time.monotonic() - t0
                if use_enc:
                    if self._rolled(c0, self.hw.counts()) >= dist - DRIVE_LEAD_M:
                        break
                    if el > timed * 2 + 0.5:
                        timed_out = True
                        break
                elif el >= timed:
                    break
        finally:
            self.hw.drive(0, 0)
        time.sleep(0.5)                                          # coast to a stop (counted: it's real travel)
        out = {"measured_m": None, "timed_out": timed_out, "wheels_m": None}
        if c0 is None:
            return out
        c = self.hw.counts()
        raw = (c[0] - c0[0], c[1] - c0[1])
        for i, side in enumerate(("left", "right")):              # checks: dead encoder, backwards encoder
            if abs(raw[i]) < DEAD_COUNTS:
                if side not in self.dead:
                    print(f"  ! {side} encoder counted {raw[i]} - not working, left out (check its wiring)")
                self.dead.add(side)
                continue
            self.dead.discard(side)
            want = sign * self.cal[f"{side}_sign"]
            if (raw[i] > 0) != (want > 0):
                self.cal[f"{side}_sign"] *= -1
                print(f"  ! {side} encoder counts backwards - its sign is now {self.cal[f'{side}_sign']:+d} (saved)")
        out["wheels_m"] = tuple(abs(raw[i]) * self._m_per_count(s) for i, s in enumerate(("left", "right")))
        out["measured_m"] = self._rolled(c0, c)
        return out

    def turn(self, deg):
        """Returns {"gyro_deg": what the gyro measured or None, "timed_out": bool}."""
        want = abs(deg) * self.tune["turn_scale"]
        way = 1 if deg > 0 else -1                               # + = left: left wheel back, right forward
        timed = min(MAX_MOVE_S, math.radians(want) / (2 * SPEED * WHEEL_SPEED_AT_FULL / TRACK_WIDTH))
        gyro = self.hw.gyro_dps() is not None
        yaw, t0, last, timed_out = 0.0, time.monotonic(), time.monotonic(), False
        self._motors(-way * SPEED, way * SPEED)
        try:
            while True:
                time.sleep(0.005)
                now = time.monotonic()
                if gyro:
                    yaw += abs(self.hw.gyro_dps()) * (now - last)
                    last = now
                    if yaw >= want - IMU_TURN_LEAD_DEG:
                        break
                    if now - t0 > timed * 2 + 0.5:
                        timed_out = True
                        break
                elif now - t0 >= timed:
                    break
        finally:
            self.hw.drive(0, 0)
        t_end = time.monotonic() + 0.5
        while gyro and time.monotonic() < t_end:                 # keep counting the coast
            time.sleep(0.005)
            now = time.monotonic()
            yaw += abs(self.hw.gyro_dps()) * (now - last)
            last = now
        if not gyro:
            time.sleep(0.5)
        return {"gyro_deg": yaw if gyro else None, "timed_out": timed_out}


# ----------------------------------------------------------------------------- corrections (pure maths, tested)
def correct_distance(cal, tune, asked_cm, actual_cm, drift_cm, result, robot_backward):
    """Update cal/tune from one straight run. Returns lines describing what changed."""
    notes = []
    m = result["measured_m"]
    if result["timed_out"]:
        return ["  ! the move hit its time limit (the encoders didn't see the distance) - NOT used. "
                "Check the encoder wiring and the counts per revolution."]
    if m and not 0.5 <= (actual_cm / 100) / m <= 2.0:
        return [f"  ! the encoders measured {m * 100:.1f} cm but you said {actual_cm:.1f} cm - more than 2x apart, "
                "NOT used. Check: the distance in cm (not mm), the encoder wiring, and the counts per revolution "
                "(CAL_LEFT/RIGHT_COUNTS_PER_REV; 360 is a guess - count one wheel turn by hand)."]
    if m:                                                        # encoders
        cal["wheel_diameter_m"] *= (actual_cm / 100) / m         # odometry: encoder metres -> real metres
        tune["distance_scale"] = min(2.0, max(0.5, tune["distance_scale"] * (asked_cm / 100) / m))   # stopping
        notes.append(f"  encoders measured {m * 100:.1f} cm -> wheel diameter {cal['wheel_diameter_m'] * 1000:.1f} mm, "
                     f"distance scale {tune['distance_scale']:.3f}")
        if result.get("wheels_m") and min(result["wheels_m"]) > 0:
            l, r = result["wheels_m"]
            notes.append(f"  (wheels: left {l * 100:.1f} cm, right {r * 100:.1f} cm)")
    else:                                                        # timed
        tune["distance_scale"] = min(2.0, max(0.5, tune["distance_scale"] * asked_cm / actual_cm))
        notes.append(f"  distance scale -> {tune['distance_scale']:.3f} (timed moves)")
    if abs(drift_cm) >= 0.3:
        # an arc of length L ending y to the side has curvature k = 2y/L^2, so (vR - vL)/v = k * track
        L, y = actual_cm / 100, drift_cm / 100
        if robot_backward:                                       # driving backwards the curve is mirrored
            y = -y
        delta = TRIM_GAIN * 2 * TRACK_WIDTH * y / (L * L)
        tune["right_trim"] *= 1 - delta / 2
        tune["left_trim"] *= 1 + delta / 2
        top = max(tune["left_trim"], tune["right_trim"])
        tune["left_trim"], tune["right_trim"] = tune["left_trim"] / top, tune["right_trim"] / top
        notes.append(f"  motor trims -> left {tune['left_trim']:.3f}, right {tune['right_trim']:.3f}")
    return notes


def correct_turn(tune, asked_deg, actual_deg, result):
    if not 0.5 <= abs(asked_deg) / abs(actual_deg) <= 2.0:
        return [f"  ! asked {abs(asked_deg):.0f} deg, you said {abs(actual_deg):.0f} deg - more than 2x apart, NOT used "
                "(check the IMU, or that you typed degrees)."]
    if result["timed_out"]:
        return ["  ! the turn hit its time limit (the gyro barely saw it turning) - NOT used. Check the IMU."]
    tune["turn_scale"] = min(2.0, max(0.5, tune["turn_scale"] * abs(asked_deg) / abs(actual_deg)))
    return [f"  turn scale -> {tune['turn_scale']:.3f}"]


# ----------------------------------------------------------------------------- the menu
def ask_float(prompt, default=None, lo=None, hi=None):
    while True:
        raw = input(f"{prompt}{f' [{default}]' if default is not None else ''}: ").strip()
        if not raw and default is not None:
            return float(default)
        try:
            v = float(raw)
        except ValueError:
            print("  a number please")
            continue
        if (lo is not None and v < lo) or (hi is not None and v > hi):
            print(f"  between {lo} and {hi} please")
            continue
        return v


def calibrate_distance(mv, state):
    mv.cal["wheel_diameter_m"] = ask_float("Wheel diameter in mm", round(mv.cal["wheel_diameter_m"] * 1000, 1),
                                           20, 200) / 1000
    back = (input("Test direction: (f)orward or (b)ackward [f]: ").strip().lower()[:1] or "f") == "b"
    dist = ask_float("Test distance in cm (20-50 works best)", 30, 5, 100)
    while True:
        input(f"\nMark the start, clear {dist:.0f} cm {'behind' if back else 'in front of'} it, then Enter ")
        res = mv.straight(dist, back)
        if res["measured_m"] is not None:
            print(f"  encoders: {res['measured_m'] * 100:.1f} cm")
        actual = ask_float("How far did it REALLY go (cm, along the original direction)", dist, 0.5, 300)
        drift = ask_float("Sideways drift (cm, + = ended LEFT of the line as seen from behind it, - = right)", 0, -50, 50)
        for line in correct_distance(mv.cal, mv.tune, dist, actual, drift, res, back != mv.swap):
            print(line)
        state["dirty"] = True
        if input("Drive again to check? (Y/n): ").strip().lower().startswith("n"):
            return


def calibrate_angle(mv, state):
    ang = ask_float("Test angle in degrees (+ = left, - = right; 90 or 360 work best)", 90, -720, 720)
    if abs(ang) < 5:
        print("  at least 5 degrees")
        return
    while True:
        input(f"\nMark where the front points, then Enter to turn {ang:+.0f} deg ")
        res = mv.turn(ang)
        if res["gyro_deg"] is not None:
            print(f"  gyro: {res['gyro_deg']:.0f} deg")
        actual = ask_float("How far did it REALLY turn (degrees)", abs(ang), 1, 1080)
        for line in correct_turn(mv.tune, ang, actual, res):
            print(line)
        state["dirty"] = True
        if input("Turn again to check? (Y/n): ").strip().lower().startswith("n"):
            return


def final_lines(mv):
    out = []
    for var, (where, key, fmt) in CAL_VARS.items():
        v = (mv.cal if where == "cal" else mv.tune)[key]
        out.append(f"{var} = {fmt.format(int(v) if fmt == '{:d}' else float(v))}")
    return out


def finish(mv, state):
    """Print the final CALIBRATION values and offer to write them into simplified_code.py."""
    lines = final_lines(mv)
    print("\n=== FINAL CALIBRATION VALUES (the CALIBRATION block at the top of simplified_code.py) ===")
    print("\n".join(lines))
    print("=" * 40)
    if not MAIN.is_file():
        print(f"({MAIN.name} is not next to this script: paste the lines above over its CALIBRATION block)")
        return
    if input(f"Write these into {MAIN.name}? (Y/n): ").strip().lower().startswith("n"):
        print("Not written - paste the lines above over the CALIBRATION block yourself.")
        return
    text = MAIN.read_text(encoding="utf-8")
    new, missing = text, []
    for line in lines:
        var = line.split(" =")[0]
        m = re.search(rf"^{var} = [^#\n]*?(\s*#.*)?$", new, re.M)
        if not m:
            missing.append(var)
            continue
        new = new[:m.start()] + line + (m.group(1) or "") + new[m.end():]
    if missing:
        print(f"! {MAIN.name} has no {', '.join(missing)} line(s) - nothing written; paste the block yourself")
        return
    bak = MAIN.with_name(MAIN.name + ".bak")
    bak.write_text(text, encoding="utf-8")
    tmp = MAIN.with_name(MAIN.name + ".tmp")
    tmp.write_text(new, encoding="utf-8")
    os.replace(tmp, MAIN)
    state["dirty"] = False
    print(f"Written into {MAIN.name} (old copy: {bak.name}). Restart it to use them.")


def load_start():
    """Starting values: the CALIBRATION block of simplified_code.py (read as text), else defaults."""
    cal = {"wheel_diameter_m": 0.065, "left_counts_per_rev": DEFAULT_COUNTS_PER_REV,
           "right_counts_per_rev": DEFAULT_COUNTS_PER_REV, "left_sign": 1, "right_sign": 1,
           "track_width_m": TRACK_WIDTH}
    tune = dict(TUNE_DEFAULT)
    try:
        text = MAIN.read_text(encoding="utf-8")
    except OSError:
        print(f"({MAIN.name} not found next to this script - starting from defaults)")
        return cal, tune
    bad_diameter = False
    for var, (where, key, _) in CAL_VARS.items():
        m = re.search(rf"^{var} = ([-+0-9.eE]+)", text, re.M)
        if m:
            v = float(m.group(1))
            if key == "wheel_diameter_m" and not 0.02 <= v <= 0.20:
                print(f"  ({var} = {v} is not a real wheel - starting from 0.065 m and distance scale 1.0)")
                bad_diameter = True
                continue
            (cal if where == "cal" else tune)[key] = (1 if v >= 0 else -1) if key.endswith("sign") else v
    if bad_diameter:
        tune["distance_scale"] = 1.0                      # it was measured with the broken diameter
    print(f"Starting from the CALIBRATION block of {MAIN.name}")
    return cal, tune


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sim", action="store_true", help="simulated robot (laptop)")
    args = ap.parse_args()
    swap = bool((read_json(HERE / "drive.json") or {}).get("swap_forward_back", False))
    print(f"Front/back: {'INVERTED' if INVERT_FRONT_BACK else 'as wired'} (INVERT_FRONT_BACK in simplified_code.py)")
    cal, tune = load_start()
    hw = SimRobot() if args.sim else RealRobot()
    mv = Mover(hw, cal, tune, swap)
    state = {"dirty": False}
    print(f"Now: {json.dumps(tune)} | forward/back {'SWAPPED' if swap else 'normal'} (drive.json)")
    try:
        while True:
            print("\n=== CALIBRATION ===\n  1  forward/backward movement (distance + drift)\n  2  angle (turning)\n"
                  "  s  show the final values / write them into simplified_code.py\n  q  quit")
            c = input("> ").strip().lower()
            if c == "1":
                calibrate_distance(mv, state)
            elif c == "2":
                calibrate_angle(mv, state)
            elif c == "s":
                finish(mv, state)
            elif c == "q":
                if state["dirty"]:
                    finish(mv, state)
                break
    except (KeyboardInterrupt, EOFError):
        print("\nStopped.")
    finally:
        hw.drive(0, 0)
        hw.close()


if __name__ == "__main__":
    main()
