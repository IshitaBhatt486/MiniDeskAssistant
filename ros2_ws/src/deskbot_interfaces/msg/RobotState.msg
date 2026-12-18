# What the base node knows, 20 times a second. Everything the other nodes need to follow the robot.
std_msgs/Header header
uint64 seq                  # +1 per message; a command's reply names the first seq that includes its effect
uint32 pose_epoch           # +1 when the pose restarted at (0, 0): map reset, or put down somewhere new
string mode                 # "robot" or "simulation"
float64 speed               # motor speed setting, 0.1-1
float64 x                   # odometry pose (m, rad, left = positive)
float64 y
float64 theta
bool moving
uint32 move_id              # changes with every new move
string move_direction       # forward, backward, left, right
string move_label
float64 move_left_s
string blocked              # why the last move was refused or stopped, "" if it was not
bool lifted
string lift_reason
uint32 lifts
uint32 pats                 # touch pad
uint32 holds
string calibrating          # running encoder calibration: its mode, "" when none
bool edges_checked
bool obstacles_ignored
float32 sonar_front         # m, NaN = no reading
float32 sonar_left
float32 sonar_right
float32 sonar_rear
int8 floor_front            # 1 = desk below, 0 = edge, -1 = no reading
int8 floor_rear
bool imu_ok                 # false: the four values below are 0 and mean nothing
float64 imu_yaw             # rad, continuous (not wrapped)
float64 imu_rate            # rad/s
float64 imu_tilt            # rad
bool imu_still
