function p = sc_params(sourceFile)
%SC_PARAMS Parameters of the digital twin of legacy/simplified_code.py (the one-file robot program).
%   p = sc_params()        reads the program's constants from ../legacy/simplified_code.py
%   p = sc_params(file)    reads them from another copy of the program ('' = built-in defaults only)
%
%   Constants the program defines (STOP_DISTANCE, LOOP_HZ, IMU_TURN_LEAD_DEG ...) are read from the Python
%   source each time, so the twin follows the code when a value is changed there. p.fromCode lists the
%   names that were found; anything not found keeps the default written below (the value on 26 Nov 2026).
%   Values that the program does not contain (motor lag, coasting, noise) are the twin's own physical model
%   and are marked "model" below.

here = fileparts(mfilename('fullpath'));
if nargin < 1
    sourceFile = fullfile(here, '..', 'legacy', 'simplified_code.py');
end

% ---- constants of the program (defaults = simplified_code.py, 26 Nov 2026) ----
c.STOP_DISTANCE = 0.20;         % m, front/rear sonar stop
c.SIDE_STOP_DISTANCE = 0.08;    % m, left/right sonar stop while turning
c.START_MARGIN = 0.03;          % m, extra clearance needed to start a move
c.SONAR_MAX = 2.0;              % m
c.SPEED_OF_SOUND = 343.0;       % m/s
c.LOOP_HZ = 50;                 % control loop
c.MAX_DURATION = 30.0;          % s, longest move
c.WHEEL_SPEED_AT_FULL = 0.25;   % m/s at 100 % PWM (the program's motor model)
c.TRACK_WIDTH = 0.12;           % m
c.STUCK_MIN_COMMAND = 0.2;
c.STUCK_MIN_COUNTS = 2;
c.STUCK_AFTER_S = 0.8;
c.MAX_STEP_M = 0.1;
c.DEFAULT_WHEEL_DIAMETER = 0.065;
c.IMU_HZ = 100;
c.IMU_STILL_GYRO = 0.03;
c.IMU_STILL_HOLD_S = 0.5;
c.IMU_BIAS_ALPHA = 0.01;
c.IMU_TURN_LEAD_DEG = 3.0;      % end a gyro turn this early (coasting)
c.DRIVE_LEAD_M = 0.005;         % end an encoder drive this early (coasting)
c.DETECT_PERIOD_S = 0.3;        % camera detections at most this often
c.DETECT_STALE_S = 1.5;
c.CAMERA_HFOV_DEG = 62.2;
c.CAMERA_X_M = 0.05;
c.OBJ_SONAR_DEG = 10.0;
c.OBJ_SONAR_MAX_M = 1.2;
c.OBJ_MAX_RANGE_M = 1.5;
c.OBJ_TURN_SKIP_DPS = 30.0;
c.OBJ_AFTER_TURN_S = 0.3;
c.OBJ_DEFAULT_RADIUS = 0.06;
c.NAV_SCAN_DEG = 40;
c.NAV_SCAN_STEPS = 10;
c.NAV_LOOK_S = 1.0;
c.NAV_SETTLE_S = 0.3;
c.NAV_FACE_DEG = 8.0;
c.NAV_LEG_M = 0.25;
c.NAV_STANDOFF_M = 0.22;
c.NAV_ARRIVE_M = 0.03;
c.NAV_MAX_LEGS = 14;
c.PEOPLE_HZ = 4.0;
c.FACE_USER_OK_DEG = 5.0;
c.FACE_USER_KEEP_DEG = 10.0;
c.FACE_USER_CONFIRM_S = 0.6;
c.FACE_USER_QUIET_S = 2.0;
c.USER_MEMORY_S = 1.0;
c.FILTER_WINDOW = 25;
c.FILTER_JUMP_M = 0.30;
c.FILTER_BOUNCES = 4;
c.FILTER_IR_FLIPS = 6;
c.FILTER_TO_EDGE = 2;
c.FILTER_TO_FLOOR = 5;
c.IR_MOUNT_M = 0.08;            % (the simulator uses 0.08 too)

found = {};
if ~isempty(sourceFile) && isfile(sourceFile)
    text = fileread(sourceFile);
    names = fieldnames(c);
    for k = 1:numel(names)
        value = readConstant(text, names{k});
        if ~isempty(value)
            c.(names{k}) = value;
            found{end + 1} = names{k}; %#ok<AGROW>
        end
    end
    pair = regexp(text, 'FILTER_TO_EDGE\s*,\s*FILTER_TO_FLOOR\s*=\s*(\d+)\s*,\s*(\d+)', 'tokens', 'once');
    if ~isempty(pair)
        c.FILTER_TO_EDGE = str2double(pair{1});
        c.FILTER_TO_FLOOR = str2double(pair{2});
        found = union(found, {'FILTER_TO_EDGE', 'FILTER_TO_FLOOR'});
    end
    gap = regexp(text, '\n\s+GAP\s*=\s*([0-9.]+)', 'tokens', 'once');
    if ~isempty(gap), c.SCANNER_GAP = str2double(gap{1}); found{end + 1} = 'SonarScanner.GAP'; end
    timeout = regexp(text, '\n\s+ECHO_TIMEOUT\s*=\s*([0-9.]+)', 'tokens', 'once');
    if ~isempty(timeout), c.ECHO_TIMEOUT = str2double(timeout{1}); found{end + 1} = 'SonarScanner.ECHO_TIMEOUT'; end
    counts = regexp(text, '"left_counts_per_rev":\s*([0-9.]+)', 'tokens', 'once');
    if ~isempty(counts), c.SIM_COUNTS_PER_REV = str2double(counts{1}); found{end + 1} = 'SIM_ENCODER'; end
    p.source = sourceFile;
else
    p.source = '';
end
if ~isfield(c, 'SCANNER_GAP'), c.SCANNER_GAP = 0.015; end
if ~isfield(c, 'ECHO_TIMEOUT'), c.ECHO_TIMEOUT = 0.07; end
if ~isfield(c, 'SIM_COUNTS_PER_REV'), c.SIM_COUNTS_PER_REV = 360; end
p.code = c;
p.fromCode = found;

% ---- geometry (simplified_code.py SONAR_MOUNT, IR at +-0.08 m) ----
%            name     angle (rad)  distance from centre (m)
p.sonars = struct('name', {'front', 'left', 'right', 'rear'}, ...
    'angle', {0, pi / 2, -pi / 2, pi}, 'offset', {0.06, 0.05, 0.05, 0.06});
p.scanOrder = [3 4 2 1];         % SONARS dict order in the program: right, rear, left, front
p.bodyRadius = 0.075;            % model: drawn body and collision radius
p.sonarCone = deg2rad(7.5);      % model: half-angle of the beam (3 rays: -cone, 0, +cone)

% ---- drive model (model) ----
p.dt = 0.002;                    % physics step, s
p.speed = 0.5;                   % the program's default speed
p.motorTauUp = 0.08;             % s, wheel speed lag while driven
p.motorTauCoast = 0.05;          % s, wheels running down after the motors are switched off (coasting)
p.deadZone = 0.08;               % PWM fraction that does not move the wheels
p.leftStrength = 1.0;            % per-motor strength (mismatch), 1 = as the program assumes
p.rightStrength = 1.0;
p.battery = 1.0;                 % multiplies both: < 1 = weak battery
p.trackTrue = c.TRACK_WIDTH;     % real wheel spacing

% ---- sensors (model) ----
p.sonarNoise = 0.004;            % m, 1 sigma
p.sonarOutlier = 0.0;            % probability that one ping is a stray echo
p.gyroNoise = 0.002;             % rad/s, 1 sigma (the program's simulated IMU)
p.gyroBias = 0.006;              % rad/s, true bias (the program's simulated IMU)
p.gyroBiasCalError = 0.0015;     % rad/s, 1 sigma: what the start-up calibration leaves
p.encCountsPerRev = c.SIM_COUNTS_PER_REV;
p.wheelDiameter = c.DEFAULT_WHEEL_DIAMETER;
p.encCalError = 0.0;             % relative error of the calibrated metres-per-count
p.useImu = true;                 % false = turns are timed ("no IMU")
p.useEncoders = true;            % false = drives are timed ("encoders not calibrated")
p.cameraLatency = 0.20;          % s from capture to detection (Pi 4: ~0.15-0.25 s)
p.bearingNoiseDeg = 1.0;         % detector box centre jitter
p.groundRangeNoise = 0.08;       % relative, ground-plane range
end

function value = readConstant(text, name)
% NAME = 0.25   or   NAME = 0.6 * GRAVITY (only plain numbers are read)
value = [];
tok = regexp(text, ['(?m)^' name '\s*=\s*([-+]?[0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?)\s*(?:#|$)'], 'tokens', 'once');
if ~isempty(tok)
    value = str2double(tok{1});
end
end
