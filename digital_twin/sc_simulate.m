function L = sc_simulate(sc, p, w)
%SC_SIMULATE Run one scenario through the digital twin of legacy/simplified_code.py.
%   [sc, p] = sc_scenario('turn_90'); L = sc_simulate(sc, p);
%   L = sc_simulate(sc, p, w)      with a world from sc_world (default: the program's simulated desk)
%
%   Ported from simplified_code.py (same rules, same constants, same names where possible):
%     - Robot._loop_inner at LOOP_HZ: sensors -> SensorFilter -> encoders -> IMU -> odometry -> stuck wheel ->
%       gyro-measured turn end -> encoder-measured drive end -> time limit -> why_unsafe -> motors.
%       Motors = direction sign x speed: the program is open loop (no PID), moves end on a measurement.
%     - Robot.start: START_MARGIN, gyro turns and encoder drives (2x time + 0.5 s backstop), timed moves.
%     - SonarScanner: one sonar at a time (right, rear, left, front), median of its last 3 readings.
%     - SensorFilter: sonar bounce detector (-> closest recent reading), IR debounce with hysteresis.
%     - Imu: gyro bias learnt while standing still, heading frozen then.
%     - People._keep_facing_step ('face me on'), Navigator._go ('go to <thing>', 'go home'),
%       Robot._update_objects + locate_detection + ObjectMap (simplified: Kalman position, 2 sightings = sure).
%   The twin's own physical model (sc_params, "model"): wheel lag, coasting, dead zone, motor mismatch,
%   battery, sonar beam and noise, gyro bias and noise, encoder quantisation, camera latency, missed detections.
%
%   L is a log with one row per control tick (50 Hz) plus pings, events, moves and navigator results.

if nargin < 2 || isempty(p), p = sc_params(); end
if nargin < 3 || isempty(w), w = sc_world(); end
c = p.code;
rng(sc.seed);

% ---------------- true robot (physics) ----------------
x = sc.start(1); y = sc.start(2); th = sc.start(3);
vl = 0; vr = 0; wheelM = [0 0];
fell = false; collided = false;
stuckSide = 0;
userXY = [nan nan];
now = 0;
ctrlDt = 1 / c.LOOP_HZ;
imuDt = 1 / c.IMU_HZ;
mpcTrue = pi * p.wheelDiameter / p.encCountsPerRev;     % metres per encoder count, real
mpcCal = mpcTrue * (1 + p.encCalError);                  % ... as the calibration believes
speed = p.speed;

% ---------------- IMU ----------------
imuYaw = 0; imuRate = 0; imuYawLast = 0;
biasEst = p.gyroBias + p.gyroBiasCalError * randn;
stillSince = nan;

% ---------------- sonar scanner ----------------
hist = repmat({zeros(0, 2)}, 1, 4);
scanIdx = 1; tScan = 0;
pings = zeros(0, 3);                                     % [t sonar reading]

% ---------------- sensor filter ----------------
sf = repmat(struct('window', [], 'last', nan, 'clean', 0, 'fault', false), 1, 4);
ff = repmat(struct('state', nan, 'count', 0, 'lastRaw', nan, 'changes', [], 'clean', 0, 'fault', false), 1, 2);
sensorSnapshot = struct('sonar', nan(1, 4), 'floor', [1 1], 'raw', [1 1]);

% ---------------- robot program state ----------------
move = [];
blocked = '';
applied = [0 0];
pose = sc.start;                                         % the program's own pose estimate (desk coordinates)
encLast = [];
encCounts = [0 0];
wheelWorking = [false false];
stuckBase = [nan nan]; stuckSince = [nan nan];
lastUserCmd = -1e9; userCmds = 0;
events = cell(0, 2);
moves = struct('t0', {}, 't1', {}, 'dir', {}, 'how', {}, 'target', {}, 'label', {}, 'endReason', {}, 'source', {});

% ---------------- camera, detector, object map ----------------
tCapture = 0.05;
pending = struct('tReady', {}, 'tCap', {}, 'dets', {});
dets = emptyDets();
detTime = -1e9; detRuns = 0; objRuns = 0; turnedAt = -1e9; lastMap = -1;
objects = struct('label', {}, 'x', {}, 'y', {}, 'n', {}, 'var', {});
radii = containers.Map({'cup', 'bottle', 'book', 'keyboard', 'cell phone', 'mouse', 'laptop', 'teddy bear'}, ...
    {0.045, 0.04, 0.10, 0.05, 0.05, 0.04, 0.12, c.OBJ_DEFAULT_RADIUS});

% ---------------- people ('face me on') ----------------
keepFacing = false; faceState = 'off';
lastTurnEnd = -1e9; offSince = nan; lastUser = []; wasMoving = false; tPeople = 0;
faceTurns = 0;

% ---------------- navigator ----------------
nav = struct('active', false, 'target', '', 'phase', '', 'tWait', 0, 't0', 0, 'cont', '', 'scanI', 0, ...
    'leg', 0, 'goal', [], 'goalLabel', '', 'step', '', 'userCmds', 0, 'lastBearing', 0, 'lastDist', 0);
navResults = cell(0, 3);
afterNavDone = false;

% ---------------- log ----------------
nCtrl = ceil(sc.duration * c.LOOP_HZ) + 5;
L = struct('name', sc.name, 'title', sc.title, 'sc', sc, 'params', p, 'world', w);
numeric = {'t', 'x', 'y', 'th', 'ex', 'ey', 'eth', 'cmdL', 'cmdR', 'vl', 'vr', 'imuYaw', 'moveDir', ...
    'userBearing', 'ux', 'uy', 'faceTurns', 'distEdge'};
for f = numeric, L.(f{1}) = nan(nCtrl, 1); end
L.sonarMed = nan(nCtrl, 4); L.sonarFilt = nan(nCtrl, 4); L.floorRaw = nan(nCtrl, 2); L.floorFilt = nan(nCtrl, 2);
L.counts = nan(nCtrl, 2); L.sonarFault = false(nCtrl, 4);
L.blocked = repmat({''}, nCtrl, 1); L.navStep = repmat({''}, nCtrl, 1); L.faceState = repmat({''}, nCtrl, 1);
L.moveLabel = repmat({''}, nCtrl, 1);
row = 0;
medianNow = nan(1, 4);

% ---------------- run ----------------
commands = sc.commands;
cmdIndex = 1;
nextCtrl = 0; nextImu = 0;
endAt = inf;
nSteps = round(sc.duration / p.dt);
for step = 0:nSteps
    now = step * p.dt;
    if now >= endAt, break; end
    if isfield(sc, 'stuck') && ~isempty(sc.stuck) && now >= sc.stuck.at, stuckSide = sc.stuck.side; end
    if isfield(sc, 'userPath') && ~isempty(sc.userPath)
        up = sc.userPath;
        userXY = [interp1(up(:, 1), up(:, 2), now, 'linear', up(end, 2)), ...
                  interp1(up(:, 1), up(:, 3), now, 'linear', up(end, 3))];
    end
    if now >= tScan - 1e-9, scannerPing(); end
    if now >= nextImu - 1e-9, imuSample(); nextImu = nextImu + imuDt; end
    if now >= tCapture - 1e-9, captureFrame(); end
    while ~isempty(pending) && now >= pending(1).tReady
        dets = pending(1).dets; detTime = pending(1).tCap; detRuns = detRuns + 1;
        pending(1) = [];
    end
    if now >= nextCtrl - 1e-9
        nextCtrl = nextCtrl + ctrlDt;
        while cmdIndex <= size(commands, 1) && now >= commands{cmdIndex, 1}
            reply = execute(commands{cmdIndex, 2}, 'user');
            note(sprintf('> %s  ->  %s', commands{cmdIndex, 2}, reply));
            cmdIndex = cmdIndex + 1;
        end
        controlTick();
        navStep();
        if now >= tPeople - 1e-9
            tPeople = tPeople + 1 / c.PEOPLE_HZ;
            peopleStep();
        end
        logRow();
        if isfield(sc, 'endWhenIdle') && sc.endWhenIdle && isinf(endAt) && now > 1 && ~nav.active ...
                && isempty(move) && cmdIndex > size(commands, 1) && abs(vl) + abs(vr) < 1e-3
            endAt = now + 1.0;
        end
    end
    physicsStep();
    if fell, logRow(); break; end
end

for f = [numeric, {'sonarMed', 'sonarFilt', 'floorRaw', 'floorFilt', 'counts', 'sonarFault', 'blocked', ...
        'navStep', 'faceState', 'moveLabel'}]
    L.(f{1}) = L.(f{1})(1:row, :);
end
L.pings = pings;
L.events = events;
L.objects = objects;
L.navResults = navResults;
L.fell = fell;
L.collided = collided;
L.encMetresPerCount = mpcCal;
L.moves = settleMoves(moves);

% =====================================================================
% physics
% =====================================================================
    function physicsStep()
        strength = [p.leftStrength p.rightStrength] * p.battery;
        v = [vl vr];
        for side = 1:2
            u = max(-1, min(1, applied(side) * strength(side)));
            target = sign(u) * max(0, abs(u) - p.deadZone) / (1 - p.deadZone) * c.WHEEL_SPEED_AT_FULL;
            if target ~= 0, tau = p.motorTauUp; else, tau = p.motorTauCoast; end
            v(side) = v(side) + (1 - exp(-p.dt / tau)) * (target - v(side));
            if side == stuckSide, v(side) = 0; end
        end
        vl = v(1); vr = v(2);
        wheelM = wheelM + v * p.dt;
        omega = (vr - vl) / p.trackTrue;
        mid = th + omega * p.dt / 2;
        nx = x + (vl + vr) / 2 * cos(mid) * p.dt;
        ny = y + (vl + vr) / 2 * sin(mid) * p.dt;
        th = th + omega * p.dt;
        if hitsBox(nx, ny, p.bodyRadius)
            if ~collided, note('COLLISION: the body touched an object'); end
            collided = true;
        else
            x = nx; y = ny;
        end
        if ~onDesk(x, y)
            fell = true;
            note('FELL OFF THE DESK: the centre of the robot passed the edge');
        end
    end

    function yes = onDesk(px, py)
        yes = px >= w.desk(1) && px <= w.desk(3) && py >= w.desk(2) && py <= w.desk(4);
    end

    function hit = hitsBox(px, py, r)
        hit = false;
        for b = 1:numel(w.boxes)
            q = w.boxes(b).rect;
            dx = max([q(1) - px, 0, px - q(3)]);
            dy = max([q(2) - py, 0, py - q(4)]);
            if hypot(dx, dy) < r, hit = true; return; end
        end
    end

% =====================================================================
% sensors
% =====================================================================
    function d = sonarTruth(k)
        m = p.sonars(k);
        ox = x + m.offset * cos(th + m.angle);
        oy = y + m.offset * sin(th + m.angle);
        d = inf;
        for a = th + m.angle + [-p.sonarCone 0 p.sonarCone]
            d = min(d, sc_ray(ox, oy, a, w));
        end
    end

    function scannerPing()
        % SonarScanner._run: ping one sensor, wait for its echo, GAP of silence, then the next one
        k = p.scanOrder(scanIdx);
        truth = sonarTruth(k);
        if truth < c.SONAR_MAX
            reading = truth + p.sonarNoise * randn;
            busy = min(2 * truth / c.SPEED_OF_SOUND, c.ECHO_TIMEOUT);
        else
            reading = c.SONAR_MAX;                  % nothing in range: the echo pulse is clamped to SONAR_MAX
            busy = 0.038;                           % HC-SR04 "no echo" pulse length
        end
        if rand < p.sonarOutlier
            reading = 0.05 + rand * (c.SONAR_MAX - 0.05);   % a stray echo
        end
        if isfield(sc, 'glitch') && ~isempty(sc.glitch) && k == sc.glitch.sonar && now >= sc.glitch.from && now < sc.glitch.to
            if mod(sum(pings(:, 2) == k), 2) == 0, reading = sc.glitch.value; end   % loose wire: jumps and back
        end
        reading = max(0.02, min(c.SONAR_MAX, reading));
        h = [hist{k}; reading now];
        hist{k} = h(max(1, end - 2):end, :);
        pings(end + 1, :) = [now k reading];
        scanIdx = mod(scanIdx, 4) + 1;
        tScan = now + 2e-4 + busy + c.SCANNER_GAP;
    end

    function v = scannerValue(k)
        % SonarScanner.value: median of 3, the closer of 2, a lone first reading, else None (NaN)
        h = hist{k};
        recent = h(now - h(:, 2) <= 1.0, 1);
        valid = sort(recent);
        if numel(valid) >= 2
            if numel(valid) == 3, v = valid(2); else, v = valid(1); end
        elseif numel(valid) == 1 && numel(recent) == 1
            v = valid(1);
        else
            v = nan;
        end
    end

    function imuSample()
        g = (vr - vl) / p.trackTrue + p.gyroBias + p.gyroNoise * randn;
        rate = g - biasEst;
        if all(applied == 0) && abs(rate) < c.IMU_STILL_GYRO
            if isnan(stillSince), stillSince = now; end
        else
            stillSince = nan;
        end
        if ~isnan(stillSince) && now - stillSince >= c.IMU_STILL_HOLD_S
            biasEst = biasEst + c.IMU_BIAS_ALPHA * (g - biasEst);   % standing still: learn the bias, hold yaw
            imuRate = 0;
        else
            imuYaw = imuYaw + rate * imuDt;
            imuRate = rate;
        end
    end

    function v = sonarFilter(k, value)
        % _SonarFilter.update
        if isnan(value), v = nan; return; end
        if value ~= sf(k).last
            sf(k).last = value;
            win = [sf(k).window value];
            win = win(max(1, end - c.FILTER_WINDOW + 1):end);
            sf(k).window = win;
            a = win(1:end - 2); b = win(2:end - 1); e = win(3:end);
            bounces = sum(abs(b - a) > c.FILTER_JUMP_M & abs(e - b) > c.FILTER_JUMP_M & (b - a) .* (e - b) < 0);
            bad = bounces >= c.FILTER_BOUNCES;
            if bad
                sf(k).clean = 0; sf(k).fault = true;
            else
                sf(k).clean = sf(k).clean + 1;
                if sf(k).clean >= c.FILTER_WINDOW, sf(k).fault = false; end
            end
        end
        if sf(k).fault, v = min(sf(k).window); else, v = value; end
    end

    function v = floorFilter(k, raw)
        % _FloorFilter.update
        changed = ~isnan(ff(k).lastRaw) && raw ~= ff(k).lastRaw;
        ch = [ff(k).changes changed];
        ff(k).changes = ch(max(1, end - c.FILTER_WINDOW + 1):end);
        ff(k).lastRaw = raw;
        if isnan(ff(k).state), ff(k).state = raw; end
        if raw == ff(k).state
            ff(k).count = 0;
        else
            ff(k).count = ff(k).count + 1;
            if raw, need = c.FILTER_TO_FLOOR; else, need = c.FILTER_TO_EDGE; end
            if ff(k).count >= need, ff(k).state = raw; ff(k).count = 0; end
        end
        bad = sum(ff(k).changes) >= c.FILTER_IR_FLIPS;
        if bad
            ff(k).clean = 0; ff(k).fault = true;
        else
            ff(k).clean = ff(k).clean + 1;
            if ff(k).clean >= c.FILTER_WINDOW, ff(k).fault = false; end
        end
        if ff(k).fault, v = 0; else, v = ff(k).state; end
    end

% =====================================================================
% control loop (Robot._loop_inner)
% =====================================================================
    function controlTick()
        sonar = nan(1, 4);
        for k = 1:4
            medianNow(k) = scannerValue(k);
            sonar(k) = sonarFilter(k, medianNow(k));
        end
        raw = [onDesk(x + c.IR_MOUNT_M * cos(th), y + c.IR_MOUNT_M * sin(th)), ...
               onDesk(x - c.IR_MOUNT_M * cos(th), y - c.IR_MOUNT_M * sin(th))];
        sensorSnapshot = struct('sonar', sonar, 'floor', [floorFilter(1, raw(1)), floorFilter(2, raw(2))], 'raw', raw);
        counts = fix(wheelM / mpcTrue);
        dyaw = imuYaw - imuYawLast; imuYawLast = imuYaw;
        stuck = whichStuck(counts);
        odometry(counts, dyaw);
        encLast = counts; encCounts = counts;
        if ~isempty(move) && ~isempty(stuck)
            blocked = sprintf('%s wheel stuck (motor on, encoder not turning)', stuck);
            note(['STOPPED: ' blocked]);
            endMove(blocked);
        end
        if ~isempty(move) && ~isnan(move.yaw0)
            if abs(imuYaw - move.yaw0) >= move.turnRad - deg2rad(c.IMU_TURN_LEAD_DEG)
                note(sprintf('Turn done: %.0f deg (gyro)', rad2deg(abs(imuYaw - move.yaw0))));
                endMove('gyro reached the angle');
            end
        end
        if ~isempty(move) && ~isnan(move.distM)
            rolled = max(abs(counts - move.enc0) * mpcCal);   % the wheel that rolled further
            if rolled >= move.distM - c.DRIVE_LEAD_M
                note(sprintf('Drive done: %.1f cm (encoders)', rolled * 100));
                endMove('encoders reached the distance');
            end
        end
        if ~isempty(move) && now >= move.until
            if ~isnan(move.distM)
                note('Drive stopped by its time limit - the encoders did not count the distance');
            end
            note('Move done');
            endMove('time');
        end
        if ~isempty(move)
            why = whyUnsafe(move.dir, sensorSnapshot, 0);
            if ~isempty(why)
                blocked = why;
                note(['STOPPED: ' why]);
                endMove(why);
            end
        end
        if ~isempty(move)
            applied = dirSign(move.dir) * speed;
        else
            applied = [0 0];
        end
        if now - lastMap >= 0.2 - 1e-9               % map + objects at 5 Hz
            lastMap = now;
            updateObjects();
        end
    end

    function s = dirSign(dir)
        switch dir
            case 'forward', s = [1 1];
            case 'backward', s = [-1 -1];
            case 'left', s = [-1 1];
            otherwise, s = [1 -1];
        end
    end

    function stuck = whichStuck(counts)
        if ~isempty(encLast)
            wheelWorking = wheelWorking | counts ~= encLast;
        end
        names = {'left', 'right'}; found = {};
        for i = 1:2
            if abs(applied(i)) < c.STUCK_MIN_COMMAND
                stuckSince(i) = nan;
            elseif isnan(stuckSince(i)) || abs(counts(i) - stuckBase(i)) >= c.STUCK_MIN_COUNTS
                stuckSince(i) = now; stuckBase(i) = counts(i);
            elseif wheelWorking(i) && now - stuckSince(i) >= c.STUCK_AFTER_S
                found{end + 1} = names{i}; %#ok<AGROW>
            end
        end
        if numel(found) == 2, stuck = 'both'; elseif numel(found) == 1, stuck = found{1}; else, stuck = ''; end
    end

    function odometry(counts, dyaw)
        % Robot._odometry: distance from the calibrated encoders (else the motor commands), heading from the gyro
        ex = pose(1); ey = pose(2); eth = pose(3);
        if ~p.useImu, dyaw = []; end
        if p.useEncoders && ~isempty(encLast)
            dl = (counts(1) - encLast(1)) * mpcCal;
            dr = (counts(2) - encLast(2)) * mpcCal;
            if abs(dl) <= c.MAX_STEP_M && abs(dr) <= c.MAX_STEP_M
                d = (dl + dr) / 2; dth = (dr - dl) / c.TRACK_WIDTH;
            else
                d = 0; dth = 0;
            end
            if ~isempty(dyaw), dth = dyaw; end
            midTh = eth + dth / 2;
            ex = ex + d * cos(midTh); ey = ey + d * sin(midTh); eth = eth + dth;
        else
            vv = applied * c.WHEEL_SPEED_AT_FULL;
            if ~isempty(dyaw), eth = eth + dyaw; else, eth = eth + (vv(2) - vv(1)) / c.TRACK_WIDTH * ctrlDt; end
            ex = ex + mean(vv) * cos(eth) * ctrlDt; ey = ey + mean(vv) * sin(eth) * ctrlDt;
        end
        pose = [ex ey atan2(sin(eth), cos(eth))];
    end

    function why = whyUnsafe(dir, r, margin)
        % Robot.why_unsafe (lift, tilt and touch are not modelled)
        why = '';
        names = {'front', 'left', 'right', 'rear'};
        switch dir
            case 'forward'
                why = needFloor(1); if isempty(why), why = needClear(1, c.STOP_DISTANCE); end
            case 'backward'
                why = needFloor(2); if isempty(why), why = needClear(4, c.STOP_DISTANCE); end
            otherwise
                why = needFloor([1 2]);
                if isempty(why), why = needClear(2, c.SIDE_STOP_DISTANCE); end
                if isempty(why), why = needClear(3, c.SIDE_STOP_DISTANCE); end
        end
        function s = needFloor(idx)
            s = '';
            irNames = {'front', 'rear'};
            for i = idx
                if ~r.floor(i), s = sprintf('%s edge detected', irNames{i}); return; end
            end
        end
        function s = needClear(k, limit)
            s = '';
            d = r.sonar(k);
            if isnan(d), s = sprintf('%s sonar unreadable', names{k});
            elseif d <= limit + margin, s = sprintf('%s obstacle at %.0f cm', names{k}, d * 100);
            end
        end
    end

    function endMove(reason)
        if isempty(move), return; end
        moves(move.idx).t1 = now;
        moves(move.idx).endReason = reason;
        move = [];
    end

% =====================================================================
% commands (Robot._execute, the movement part)
% =====================================================================
    function reply = execute(text, source)
        if strcmp(source, 'user')
            lastUserCmd = now; userCmds = userCmds + 1;
        end
        words = strsplit(strtrim(lower(text)));
        cmd = words{1}; args = words(2:end);
        reply = '';
        switch cmd
            case {'forward', 'back'}
                if strcmp(cmd, 'forward'), dir = 'forward'; label = 'Forward'; else, dir = 'backward'; label = 'Backward'; end
                d = parseDistance(strjoin(args, ''));
                if ~isnan(d)
                    reply = startMove(dir, 0, label, nan, d, source);
                else
                    seconds = 1.0;
                    if ~isempty(args), seconds = str2double(args{1}); end
                    reply = startMove(dir, seconds, label, nan, nan, source);
                end
            case {'left', 'right'}
                deg = regexp(strjoin(args, ''), '^(\d+(?:\.\d+)?)(?:deg|degrees?|°)$', 'tokens', 'once');
                if ~isempty(deg)
                    reply = startMove(cmd, 0, ['Turn ' cmd], str2double(deg{1}), nan, source);
                elseif ~isempty(args)
                    reply = startMove(cmd, str2double(args{1}), ['Turn ' cmd], nan, nan, source);
                else
                    reply = startMove(cmd, 0, ['Turn ' cmd], 90, nan, source);
                end
            case 'turn'
                deg = str2double(args{1});
                if abs(deg) < 1 || abs(deg) > 1080
                    reply = 'Angle must be 1-1080 degrees';
                elseif deg > 0
                    reply = startMove('left', 0, 'Turn left', abs(deg), nan, source);
                else
                    reply = startMove('right', 0, 'Turn right', abs(deg), nan, source);
                end
            case 'spin'
                reply = startMove('left', 0, 'Spin left', 360, nan, source);
            case 'stop'
                endMove('stop'); applied = [0 0];
                reply = 'Stopped';
            case 'speed'
                speed = max(0.1, min(1.0, str2double(args{1})));
                reply = sprintf('Speed %.2f', speed);
            case 'go'
                target = strjoin(args, ' ');
                target = regexprep(target, '^(to )?(the |my |a |an )?', '');
                reply = navStart(target);
            case 'face'
                if any(strcmp(args, 'on'))
                    keepFacing = true; offSince = nan;
                    reply = 'I''ll keep facing you';
                elseif any(strcmp(args, 'off'))
                    keepFacing = false;
                    reply = 'OK, I''ll stop following you';
                else
                    u = userNow();
                    if isempty(u), reply = 'I can''t see you right now';
                    elseif abs(u(1)) < c.FACE_USER_OK_DEG, reply = 'I''m already looking at you';
                    else, reply = execute(sprintf('turn %.0f', u(1)), 'face'); lastTurnEnd = now + 3;
                    end
                end
            otherwise
                reply = ['Unknown command: ' text];
        end
    end

    function d = parseDistance(s)
        d = nan;
        tok = regexp(s, '^(\d+(?:\.\d+)?)(cm|mm|m)$', 'tokens', 'once');
        if isempty(tok), return; end
        value = str2double(tok{1});
        switch tok{2}
            case 'cm', d = value / 100;
            case 'mm', d = value / 1000;
            otherwise, d = value;
        end
    end

    function reply = startMove(dir, seconds, label, turnDeg, distM, source)
        % Robot.start
        why = whyUnsafe(dir, sensorSnapshot, c.START_MARGIN);
        if ~isempty(why)
            blocked = why;
            reply = ['Not moving: ' why];
            return
        end
        if ~isempty(move), endMove('replaced by a new move'); end
        mv = struct('dir', dir, 'label', label, 't0', now, 'until', 0, 'yaw0', nan, 'turnRad', nan, ...
            'distM', nan, 'enc0', [0 0], 'idx', 0);
        how = 'time'; target = seconds;
        if ~isnan(turnDeg)
            timed = min(c.MAX_DURATION, deg2rad(turnDeg) / (2 * speed * c.WHEEL_SPEED_AT_FULL / c.TRACK_WIDTH));
            target = turnDeg;
            if p.useImu
                seconds = timed * 2 + 0.5; mv.turnRad = deg2rad(turnDeg); mv.yaw0 = imuYaw; how = 'gyro';
            else
                seconds = timed; how = 'timed turn';
            end
        end
        if ~isnan(distM)
            timed = min(c.MAX_DURATION, distM / max(0.01, speed * c.WHEEL_SPEED_AT_FULL));
            target = distM;
            if p.useEncoders
                seconds = timed * 2 + 0.5; mv.distM = distM; mv.enc0 = encCounts; how = 'encoders';
            else
                seconds = timed; how = 'timed drive';
            end
        end
        seconds = max(0.05, min(c.MAX_DURATION, seconds));
        mv.until = now + seconds;
        blocked = '';
        stuckSince = [nan nan];
        moves(end + 1) = struct('t0', now, 't1', nan, 'dir', dir, 'how', how, 'target', target, ...
            'label', label, 'endReason', '', 'source', source);
        mv.idx = numel(moves);
        move = mv;
        reply = sprintf('%s (%s)', label, how);
    end

% =====================================================================
% camera, detector and object map
% =====================================================================
    function d = emptyDets()
        d = struct('label', {}, 'bearing', {}, 'range', {}, 'radius', {});
    end

    function captureFrame()
        tCapture = now + c.DETECT_PERIOD_S;
        cx = x + c.CAMERA_X_M * cos(th); cy = y + c.CAMERA_X_M * sin(th);
        found = emptyDets();
        things = {};
        for b = 1:numel(w.boxes)
            q = w.boxes(b).rect;
            things(end + 1, :) = {w.boxes(b).label, [(q(1) + q(3)) / 2, (q(2) + q(4)) / 2], ...
                min(q(3) - q(1), q(4) - q(2)) / 2, 2.5}; %#ok<AGROW>
        end
        if ~any(isnan(userXY)), things(end + 1, :) = {'person', userXY, 0.2, 4.0}; end
        blur = abs((vr - vl) / p.trackTrue) > 1.0;        % fast turn: most detections are lost to blur
        for k = 1:size(things, 1)
            centre = things{k, 2};
            bearing = rad2deg(wrapAngle(atan2(centre(2) - cy, centre(1) - cx) - th));
            range = hypot(centre(1) - cx, centre(2) - cy);
            missed = rand < 0.08 || (blur && rand < 0.7);
            if abs(bearing) <= c.CAMERA_HFOV_DEG / 2 - 2 && range <= things{k, 4} && ~missed
                found(end + 1) = struct('label', things{k, 1}, 'bearing', bearing + p.bearingNoiseDeg * randn, ...
                    'range', range, 'radius', things{k, 3}); %#ok<AGROW>
            end
        end
        pending(end + 1) = struct('tReady', now + p.cameraLatency, 'tCap', now, 'dets', {found});
    end

    function updateObjects()
        % Robot._update_objects + locate_detection + ObjectMap.update (association by label + distance)
        if detRuns == objRuns, return; end
        objRuns = detRuns;
        turning = ~isempty(move) && any(strcmp(move.dir, {'left', 'right'}));
        if turning || abs(rad2deg(imuRate)) > c.OBJ_TURN_SKIP_DPS
            turnedAt = now; return
        end
        if detTime < turnedAt + c.OBJ_AFTER_TURN_S, return; end
        front = sensorSnapshot.sonar(1);
        for k = 1:numel(dets)
            dk = dets(k);
            if strcmp(dk.label, 'person'), continue; end
            b = deg2rad(dk.bearing);
            rGround = max(0.02, (dk.range - dk.radius) * (1 + p.groundRangeNoise * randn));
            point = [];
            if ~isnan(front) && front < c.OBJ_SONAR_MAX_M && abs(dk.bearing) <= c.OBJ_SONAR_DEG
                rSonar = front + (p.sonars(1).offset - c.CAMERA_X_M);
                if abs(rSonar - rGround) < max(0.08, 0.4 * rGround)
                    point = [rSonar, 0.02^2 + (rSonar * 0.03)^2];
                elseif rGround > rSonar + 0.15
                    continue
                end
            end
            if isempty(point)
                if rGround > c.OBJ_MAX_RANGE_M, continue; end
                point = [rGround, (0.02 + 0.10 * rGround^2)^2];
            end
            if isKey(radii, dk.label), rad = radii(dk.label); else, rad = c.OBJ_DEFAULT_RADIUS; end
            r = point(1) + rad;
            px = c.CAMERA_X_M + r * cos(b); py = r * sin(b);
            wx = pose(1) + px * cos(pose(3)) - py * sin(pose(3));
            wy = pose(2) + px * sin(pose(3)) + py * cos(pose(3));
            best = 0; bestD = inf;
            for j = 1:numel(objects)
                dj = hypot(objects(j).x - wx, objects(j).y - wy);
                if strcmp(objects(j).label, dk.label) && dj < 0.15 + 2 * sqrt(objects(j).var) && dj < bestD
                    best = j; bestD = dj;
                end
            end
            if best == 0
                objects(end + 1) = struct('label', dk.label, 'x', wx, 'y', wy, 'n', 1, 'var', point(2)); %#ok<AGROW>
            else
                o = objects(best);
                gain = o.var / (o.var + point(2));
                o.x = o.x + gain * (wx - o.x); o.y = o.y + gain * (wy - o.y);
                o.var = (1 - gain) * o.var; o.n = o.n + 1;
                objects(best) = o;
            end
        end
    end

    function j = findObject(label)
        j = 0; bestD = inf;
        for i = 1:numel(objects)
            if strcmp(objects(i).label, label) && objects(i).n >= 2
                d = hypot(objects(i).x - pose(1), objects(i).y - pose(2));
                if d < bestD, j = i; bestD = d; end
            end
        end
    end

% =====================================================================
% people: 'face me on' (People._keep_facing_step)
% =====================================================================
    function u = userNow()
        u = [];
        if now - detTime <= c.DETECT_STALE_S
            for k = 1:numel(dets)
                if strcmp(dets(k).label, 'person')
                    u = [dets(k).bearing detTime];
                    lastUser = [u now];
                    return
                end
            end
        end
        if ~isempty(lastUser) && now - lastUser(3) <= c.USER_MEMORY_S
            u = lastUser(1:2);
        end
    end

    function peopleStep()
        moving = ~isempty(move);
        if wasMoving && ~moving, lastTurnEnd = now; end
        wasMoving = moving;
        if ~keepFacing, faceState = 'off'; return; end
        if ~(isempty(move) && ~nav.active && now - lastUserCmd >= c.FACE_USER_QUIET_S)
            faceState = 'waiting (busy)'; offSince = nan; return
        end
        u = userNow();
        if isempty(u), faceState = 'can''t see you'; offSince = nan; return; end
        if u(2) < lastTurnEnd + c.OBJ_AFTER_TURN_S, faceState = 'settling'; return; end
        if abs(u(1)) <= c.FACE_USER_KEEP_DEG, faceState = 'facing you'; offSince = nan; return; end
        if isnan(offSince), offSince = now; end
        faceState = sprintf('you''re %.0f deg off', u(1));
        if now - offSince >= c.FACE_USER_CONFIRM_S
            offSince = nan;
            execute(sprintf('turn %.0f', u(1)), 'face');
            lastTurnEnd = now + 3.0;
            faceTurns = faceTurns + 1;
        end
    end

% =====================================================================
% navigator: 'go to the cup', 'go home' (Navigator._go as a state machine)
% =====================================================================
    function reply = navStart(target)
        nav.active = true; nav.target = target; nav.scanI = 0; nav.leg = 0; nav.goal = [];
        nav.userCmds = userCmds;
        g = navTarget();
        if isempty(g)
            nav.step = sprintf('looking for the %s', target);
            navLook('scan_look');
        else
            nav.goal = g;
            navDecide();
        end
        reply = sprintf('Going to %s', target);
    end

    function g = navTarget()
        if strcmp(nav.target, 'home')
            g = [sc.start(1:2) 0]; nav.goalLabel = 'start';
            return
        end
        j = findObject(nav.target);
        if j == 0, g = []; return; end
        if isKey(radii, objects(j).label), rad = radii(objects(j).label); else, rad = c.OBJ_DEFAULT_RADIUS; end
        g = [objects(j).x objects(j).y rad]; nav.goalLabel = objects(j).label;
    end

    function navLook(cont)
        nav.phase = 'look'; nav.tWait = now + c.NAV_LOOK_S; nav.cont = cont;
    end

    function navDo(cmd, cont)
        reply = execute(cmd, 'nav');
        if startsWith(reply, 'Not moving')
            navContinue(cont, erase(reply, 'Not moving: '));
            return
        end
        nav.phase = 'do'; nav.t0 = now; nav.tWait = now + 0.1; nav.cont = cont;
    end

    function navStep()
        if ~nav.active, return; end
        if userCmds ~= nav.userCmds
            endMove('stop'); applied = [0 0];
            navFinish('cancelled'); return
        end
        switch nav.phase
            case 'look'
                if now >= nav.tWait, navContinue(nav.cont, findObject(nav.target)); end
            case 'do'
                if now >= nav.tWait && isempty(move)
                    nav.phase = 'settle'; nav.tWait = now + c.NAV_SETTLE_S;
                elseif now - nav.t0 > c.MAX_DURATION + 2
                    endMove('stop'); navContinue(nav.cont, 'the move did not finish');
                end
            case 'settle'
                if now >= nav.tWait, navContinue(nav.cont, blocked); end
        end
    end

    function navContinue(cont, arg)
        home = strcmp(nav.target, 'home');
        switch cont
            case 'scan_look'
                if arg > 0
                    nav.goal = navTarget(); nav.leg = 0; navDecide();
                else
                    navDo(sprintf('turn %d', c.NAV_SCAN_DEG), 'scan_turn');
                end
            case 'scan_turn'
                if ~isempty(arg), navFinish(['stopped while looking: ' arg]); return; end
                nav.scanI = nav.scanI + 1;
                if nav.scanI >= c.NAV_SCAN_STEPS
                    navFinish(sprintf('couldn''t find a %s after looking all around', nav.target));
                else
                    nav.step = sprintf('looking for the %s (%d deg turned)', nav.target, nav.scanI * c.NAV_SCAN_DEG);
                    navLook('scan_look');
                end
            case 'turn'
                if ~isempty(arg), navFinish(['stopped while turning: ' arg]); return; end
                if home, navNext(); else, navLook('turn_look'); end
            case 'turn_look'
                g = navTarget(); if ~isempty(g), nav.goal = g; end
                navNext();
            case 'drive'
                if ~isempty(arg)
                    front = sensorSnapshot.sonar(1);
                    g = nav.goal;
                    if contains(arg, 'front obstacle') && ~home && abs(nav.lastBearing) < 12 && ~isnan(front) ...
                            && front <= nav.lastDist - g(3) - p.sonars(1).offset + 0.08
                        navFinish(sprintf('arrived: %s %.0f cm in front of me (the sonar stop)', nav.goalLabel, front * 100));
                    else
                        navFinish(['stopped: ' arg ' - something is in the way']);
                    end
                    return
                end
                if home, navNext(); else, navLook('drive_look'); end
            case 'drive_look'
                g = navTarget();
                if isempty(g), navFinish(sprintf('lost sight of the %s', nav.target)); return; end
                nav.goal = g; navNext();
        end
    end

    function navNext()
        nav.leg = nav.leg + 1;
        navDecide();
    end

    function navDecide()
        if nav.leg >= c.NAV_MAX_LEGS, navFinish(sprintf('gave up after %d steps', c.NAV_MAX_LEGS)); return; end
        g = nav.goal;
        home = strcmp(nav.target, 'home');
        dist = hypot(g(1) - pose(1), g(2) - pose(2));
        bearing = mod(rad2deg(atan2(g(2) - pose(2), g(1) - pose(1)) - pose(3)) + 180, 360) - 180;
        nav.lastBearing = bearing; nav.lastDist = dist;
        if home, toGo = dist; else, toGo = dist - (g(3) + p.sonars(1).offset + c.NAV_STANDOFF_M); end
        if toGo <= c.NAV_ARRIVE_M
            if home
                navFinish(sprintf('arrived back where I started (%.0f cm off by its own estimate)', dist * 100));
            else
                navFinish(sprintf('arrived: %s %.0f cm in front of me', nav.goalLabel, ...
                    max(0, dist - g(3) - p.sonars(1).offset) * 100));
            end
            return
        end
        if abs(bearing) > c.NAV_FACE_DEG
            nav.step = sprintf('turning %+.0f deg to face the %s', bearing, nav.goalLabel);
            navDo(sprintf('turn %.0f', bearing), 'turn');
        else
            stepM = min(c.NAV_LEG_M, toGo);
            nav.step = sprintf('driving %.0f cm towards the %s (%.0f cm to go)', stepM * 100, nav.goalLabel, toGo * 100);
            navDo(sprintf('forward %dcm', max(1, round(stepM * 100))), 'drive');
        end
    end

    function navFinish(result)
        nav.active = false; nav.phase = ''; nav.step = '';
        navResults(end + 1, :) = {now, nav.target, result};
        note(sprintf('Go to %s: %s', nav.target, result));
        if isfield(sc, 'afterNav') && ~isempty(sc.afterNav) && ~afterNavDone
            afterNavDone = true;
            commands(end + 1, :) = {now + 1.0, sc.afterNav};
        end
    end

% =====================================================================
% log
% =====================================================================
    function note(msg)
        events(end + 1, :) = {now, msg};
    end

    function logRow()
        row = row + 1;
        L.t(row) = now; L.x(row) = x; L.y(row) = y; L.th(row) = th;
        L.ex(row) = pose(1); L.ey(row) = pose(2); L.eth(row) = pose(3);
        L.cmdL(row) = applied(1); L.cmdR(row) = applied(2); L.vl(row) = vl; L.vr(row) = vr;
        L.imuYaw(row) = imuYaw;
        dirs = {'forward', 'backward', 'left', 'right'};
        if isempty(move), L.moveDir(row) = 0; L.moveLabel{row} = '';
        else, L.moveDir(row) = find(strcmp(dirs, move.dir)); L.moveLabel{row} = move.label; end
        if ~any(isnan(userXY))
            L.ux(row) = userXY(1); L.uy(row) = userXY(2);
            L.userBearing(row) = rad2deg(wrapAngle(atan2(userXY(2) - y, userXY(1) - x) - th));
        end
        L.faceTurns(row) = faceTurns;
        L.distEdge(row) = min([x - w.desk(1), w.desk(3) - x, y - w.desk(2), w.desk(4) - y]);
        L.sonarMed(row, :) = medianNow; L.sonarFilt(row, :) = sensorSnapshot.sonar;
        L.floorRaw(row, :) = sensorSnapshot.raw; L.floorFilt(row, :) = sensorSnapshot.floor;
        L.counts(row, :) = encCounts; L.sonarFault(row, :) = [sf.fault];
        L.blocked{row} = blocked; L.navStep{row} = nav.step; L.faceState{row} = faceState;
    end

    function m = settleMoves(m)
        % What each move really did, measured once the wheels stopped (coasting included).
        for i = 1:numel(m)
            i0 = find(L.t >= m(i).t0, 1);
            t1 = m(i).t1; if isnan(t1), t1 = L.t(end); end
            stopAt = L.t(end);
            if i < numel(m), stopAt = m(i + 1).t0; end
            iS = find(L.t > t1 & abs(L.vl) + abs(L.vr) < 1e-3 & L.t <= stopAt, 1);
            if isempty(iS), iS = find(L.t <= stopAt, 1, 'last'); end
            m(i).iStart = i0; m(i).iSettled = iS;
            m(i).travel = sum(hypot(diff(L.x(i0:iS)), diff(L.y(i0:iS))));
            m(i).turned = rad2deg(L.th(iS) - L.th(i0));
            m(i).coast = sum(hypot(diff(L.x(find(L.t >= t1, 1):iS)), diff(L.y(find(L.t >= t1, 1):iS))));
        end
        if isempty(m)
            m = struct('t0', {}, 't1', {}, 'dir', {}, 'how', {}, 'target', {}, 'label', {}, 'endReason', {}, ...
                'source', {}, 'iStart', {}, 'iSettled', {}, 'travel', {}, 'turned', {}, 'coast', {});
        end
    end
end

function a = wrapAngle(a)
a = atan2(sin(a), cos(a));
end
