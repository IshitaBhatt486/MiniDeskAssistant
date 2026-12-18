"""Pure helpers: command routing, poses, the map format. No ROS here, so they are tested on their own."""

import math

# The node that runs each command word of simplified_code.py. A word that is not listed is answered locally.
OWNERS = {
    "base": "forward back left right spin turn stop speed status imu touch lift encoders calibrate cal motors motor "
            "obstacles drive",
    "camera": "photo picture snap invert flip camera",
    "detector": "see look what detect",
    "mapping": "slam objects where where's wheres",
    "navigator": "go goto find come scan nav",
    "people": "face greet greeter people focus pomodoro",
    "oled": "oled",
    "phone": "phone",
    "assistant": "ask hey ai heard assistant weather joke wiki wikipedia convert idea ideas remind todo task tasks "
                 "done undone reopen",
    "dashboard": "gesture gestures dance boogie songs voice voices sounds sound beep sfx rps rock paper scissors "
                 "links link",
}
WORDS = {word: node for node, words in OWNERS.items() for word in words.split()}
ALIASES = {"f": "forward", "fwd": "forward", "b": "back", "backward": "back", "l": "left", "r": "right", "x": "stop",
           "s": "stop"}                                  # the same as Robot._execute
NODES = tuple(OWNERS)


def owner_of(text):
    """The node that runs this command line, or None (help, quit, an unknown word)."""
    words = text.strip().lower().split()
    if not words:
        return None
    cmd, args = ALIASES.get(words[0], words[0]), words[1:]
    if cmd == "map":
        return "navigator" if args[:1] == ["scan"] else "base" if args[:1] == ["reset"] else None
    if cmd == "sim":
        return "phone" if args[:1] == ["phone"] else "base"
    if cmd == "turn" and args[:2] == ["at", "me"]:
        return "people"
    return WORDS.get(cmd)


# ----- poses: (x, y, theta) -----
def compose(a, b):
    """Pose b, given in frame a, in a's parent frame."""
    c, s = math.cos(a[2]), math.sin(a[2])
    th = a[2] + b[2]
    return a[0] + c * b[0] - s * b[1], a[1] + s * b[0] + c * b[1], math.atan2(math.sin(th), math.cos(th))


def inverse(a):
    c, s = math.cos(a[2]), math.sin(a[2])
    return -c * a[0] - s * a[1], s * a[0] - c * a[1], -a[2]


def yaw_quaternion(th):
    """(x, y, z, w)"""
    return 0.0, 0.0, math.sin(th / 2), math.cos(th / 2)


# ----- the map: evidence counters -clamp..clamp <-> OccupancyGrid percent (-1 = unknown), without loss -----
def grid_to_percent(rows, clamp):
    return [-1 if v == 0 else round((v + clamp) * 50 / clamp) for row in rows for v in row]


def percent_to_grid(data, n, clamp):
    cells = [0 if p < 0 else round(p * clamp / 50) - clamp for p in data]
    return [cells[j * n:(j + 1) * n] for j in range(n)]


def wheel_commands(v, w, track_width, full_speed):
    """(left, right) motor commands -1..1 for v m/s and w rad/s. Too fast: both are scaled down, keeping the curve."""
    left, right = (v - w * track_width / 2) / full_speed, (v + w * track_width / 2) / full_speed
    top = max(1.0, abs(left), abs(right))
    return left / top, right / top
