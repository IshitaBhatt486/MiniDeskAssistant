function S = sc_observations(folder, logs, R, p, selftest)
%SC_OBSERVATIONS Measure every run and write outputs/observations.md and outputs/summary.csv.
%   S = sc_observations(folder, logs, R, p, selftest)
%   logs: cell array of sc_simulate logs, R: sc_studies result, selftest: lines from sc_selftest.
%   The numbers are computed from the logs every run, so the file always matches the graphs beside it.

c = p.code;
md = {};
add('# Digital twin observations');
add('');
add(sprintf('Generated %s by `run_simplified_twin` from `%s`.', char(datetime('now', 'Format', 'yyyy-MM-dd HH:mm')), ...
    relative(p.source)));
add(sprintf('%d constants were read from the program (%s, ...). What the numbers mean: `digital_twin/docs/interpretation.md`.', ...
    numel(p.fromCode), strjoin(p.fromCode(1:min(6, end)), ', ')));
add('');
add('## Self-test');
add('');
for k = 1:numel(selftest), add(['- ' selftest{k}]); end
add('');
add('## Scenarios');
add('');
rows = struct('scenario', {}, 'what_happened', {}, 'key_number', {}, 'final_x_m', {}, 'final_y_m', {}, ...
    'final_heading_deg', {}, 'estimate_error_cm', {}, 'duration_s', {});
for k = 1:numel(logs)
    L = logs{k};
    [lines, key] = measure(L, c, p);
    add(sprintf('### %s', L.name));
    add('');
    add(['*' L.title '*']);
    add('');
    for j = 1:numel(lines), add(['- ' lines{j}]); end
    add('');
    add('Event log:');
    add('');
    add('```');
    for e = 1:size(L.events, 1), add(sprintf('%6.2f s  %s', L.events{e, 1}, L.events{e, 2})); end
    add('```');
    add('');
    add(sprintf('Graphs: `media/digital_twin/graphs/%s.png` - animation: `media/digital_twin/animations/%s.gif` - data: `data/%s.csv`', L.name, L.name, L.name));
    add('');
    rows(end + 1) = struct('scenario', string(L.name), 'what_happened', string(lines{1}), 'key_number', string(key), ...
        'final_x_m', L.x(end), 'final_y_m', L.y(end), 'final_heading_deg', rad2deg(L.th(end)), ...
        'estimate_error_cm', 100 * hypot(L.x(end) - L.ex(end), L.y(end) - L.ey(end)), 'duration_s', L.t(end)); %#ok<AGROW>
end

% ---------------- studies ----------------
add('## Repeatability (Monte Carlo)');
add('');
add(sprintf('%d random robots: each motor 88-100 %% strength, battery 70-100 %%, coasting time constant 30-80 ms, dead zone 5-12 %%, encoder calibration error 2 %% (1 sigma).', max(R.mc.trial)));
add('');
add('| method | mean error | spread (1 sd) | worst low | worst high |');
add('| --- | --- | --- | --- | --- |');
for k = 1:height(R.mcSummary)
    m = R.mcSummary.method(k);
    if startsWith(m, 'drive'), u = 'cm'; else, u = 'deg'; end
    add(sprintf('| %s | %+.1f %s | %.1f %s | %+.1f %s | %+.1f %s |', m, R.mcSummary.mean_error(k), u, R.mcSummary.std_error(k), u, ...
        R.mcSummary.min_error(k), u, R.mcSummary.max_error(k), u));
end
drift = R.mc.heading_drift_deg(R.mc.method == "drive: encoders");
add('');
add(sprintf('- Heading drift during `forward 30cm` (no steering correction): mean %+.1f deg, worst %.1f deg.', mean(drift), max(abs(drift))));
add('');
add('## Lead tuning');
add('');
add(sprintf('- `DRIVE_LEAD_M`: in the code %.1f cm. The further wheel lands closest to 30 cm with **%.2f cm** (its error %+.2f cm at the code value, %+.2f cm at the best).', ...
    100 * c.DRIVE_LEAD_M, 100 * R.lead.bestDriveWheel, interp1(R.lead.driveWheel.values, R.lead.driveWheel.mean, c.DRIVE_LEAD_M, 'linear', 'extrap'), ...
    min(abs(R.lead.driveWheel.mean)) * sign(R.lead.driveWheel.mean(R.lead.driveWheel.values == R.lead.bestDriveWheel))));
add(sprintf('- The robot centre lands closest to 30 cm with %.2f cm (it is shorter than the further wheel whenever the motors differ).', 100 * R.lead.bestDrive));
add(sprintf('- `IMU_TURN_LEAD_DEG`: in the code %g deg. `turn 90` lands closest to 90 deg with **%g deg** (error %+.1f deg at the code value).', ...
    c.IMU_TURN_LEAD_DEG, R.lead.bestTurn, interp1(R.lead.turn.values, R.lead.turn.mean, c.IMU_TURN_LEAD_DEG, 'linear', 'extrap')));
add('- Both depend on how far the real robot coasts, which the twin can only assume (30-80 ms). Measure on the robot before changing the code.');
add('');
add('## Stopping vs speed');
add('');
add('| speed | real gap to the book (limit 20 cm) | centre to the desk edge | body over the edge | fell |');
add('| --- | --- | --- | --- | --- |');
for k = 1:height(R.speed)
    s = R.speed(k, :);
    add(sprintf('| %.1f | %.1f cm | %.1f cm | %.1f cm | %s |', s.speed, s.front_gap_cm, s.centre_to_edge_cm, s.body_over_edge_cm, yesno(s.fell)));
end
add('');

writelines(string(md), fullfile(folder, 'observations.md'));
S = struct2table(rows);
writetable(S, fullfile(folder, 'summary.csv'));

    function add(s)
        md{end + 1} = s;
    end
end

% =====================================================================
function [lines, key] = measure(L, c, p)
lines = {};
m = L.moves;
switch L.sc.what
    case 'distance'
        mv = m(1);
        wheel = 100 * max(abs(L.counts(mv.iSettled, :) - L.counts(mv.iStart, :))) * L.encMetresPerCount / (1 + p.encCalError);
        lines{end + 1} = sprintf('Ended by: %s at t = %.2f s. The robot centre really travelled **%.1f cm** of 30 cm (error %+.1f cm).', ...
            mv.endReason, mv.t1, 100 * mv.travel, 100 * (mv.travel - 0.30));
        lines{end + 1} = sprintf('The further wheel rolled %.1f cm; coasting after the motors stopped added %.2f cm.', wheel, 100 * mv.coast);
        lines{end + 1} = sprintf('Heading drifted **%.1f deg** (the left motor is weaker and the program does not steer while driving).', mv.turned);
        lines{end + 1} = sprintf('The robot''s own estimate of where it is: %.1f cm from the truth at the end.', 100 * hypot(L.x(end) - L.ex(end), L.y(end) - L.ey(end)));
        key = sprintf('%.1f cm of 30 cm, %.1f deg drift', 100 * mv.travel, mv.turned);
    case 'angle'
        mv = m(1);
        lines{end + 1} = sprintf('Ended by: %s at t = %.2f s. Really turned **%.1f deg** of 90 (error %+.1f deg).', ...
            mv.endReason, mv.t1, mv.turned, mv.turned - 90);
        lines{end + 1} = sprintf('Gyro yaw at the end: %.1f deg (true heading %.1f deg).', rad2deg(L.imuYaw(end) - L.imuYaw(1)), rad2deg(L.th(end) - L.th(1)));
        key = sprintf('%.1f deg of 90', mv.turned);
    case 'obstacle'
        mv = m(1);
        i = find(L.t >= mv.t1, 1);
        gap = trueGap(L, mv.iSettled, p);
        P = L.pings(L.pings(:, 2) == 1, :);
        truth = arrayfun(@(t) trueGap(L, find(L.t >= t, 1), p), P(:, 1));
        stray = sum(abs(P(:, 3) - truth) > 0.10);
        lines{end + 1} = sprintf('Stopped by the front sonar at t = %.2f s with the filtered reading at %.1f cm; after coasting the real gap to the book was **%.1f cm** (limit %.0f cm).', ...
            mv.t1, 100 * L.sonarFilt(i, 1), 100 * gap, 100 * c.STOP_DISTANCE);
        lines{end + 1} = sprintf('The front sonar was pinged every %.0f ms on average (one sonar at a time; sonars with no echo wait ~38 ms each).', 1000 * mean(diff(P(:, 1))));
        lines{end + 1} = sprintf('%d of %d front pings were stray echoes (> 10 cm off); after the median of 3, %d short spike(s) still reached the safety rule.', ...
            stray, size(P, 1), spikes(L));
        refused = L.events(contains(L.events(:, 2), 'Not moving'), 2);
        if ~isempty(refused), lines{end + 1} = ['Second `forward` was refused: ' strtrim(extractAfter(refused{1}, '->'))]; end
        if numel(m) >= 2, lines{end + 1} = sprintf('`back 5cm` then moved %.1f cm away.', 100 * m(2).travel); end
        lines{end + 1} = sprintf('Collision: %s.', yesno(L.collided));
        key = sprintf('real gap %.1f cm', 100 * gap);
    case 'edge'
        edge = L.world.desk(3);
        iEdge = find(L.floorRaw(:, 1) == 0, 1);
        mv = m(1);
        lines{end + 1} = sprintf('The front IR first saw no desk at t = %.2f s; the debounced reading stopped the move at t = %.2f s (%.0f ms later).', ...
            L.t(iEdge), mv.t1, 1000 * (mv.t1 - L.t(iEdge)));
        lines{end + 1} = sprintf('Final position: robot centre **%.1f cm** before the edge, front of the body %.1f cm %s it.', ...
            100 * (edge - L.x(end)), 100 * abs(edge - L.x(end) - p.bodyRadius), overOrBefore(edge - L.x(end) - p.bodyRadius));
        lines{end + 1} = sprintf('Fell off: %s.', yesno(L.fell));
        key = sprintf('centre %.1f cm from edge', 100 * (edge - L.x(end)));
    case 'stuck'
        mv = m(1);
        lines{end + 1} = sprintf('The left wheel jammed at t = %.2f s; the program stopped at t = %.2f s (**%.2f s** later, STUCK_AFTER_S = %.1f).', ...
            L.sc.stuck.at, mv.t1, mv.t1 - L.sc.stuck.at, c.STUCK_AFTER_S);
        lines{end + 1} = sprintf('Meanwhile the robot pivoted **%.0f deg** on the jammed wheel and travelled %.1f cm in all.', mv.turned, 100 * mv.travel);
        key = sprintf('found after %.2f s, %.0f deg pivot', mv.t1 - L.sc.stuck.at, mv.turned);
    case 'face'
        faceMoves = m(strcmp({m.source}, 'face'));
        b = abs(L.userBearing);
        inView = b <= c.CAMERA_HFOV_DEG / 2;
        lines{end + 1} = sprintf('%d turns toward the person. Each turn started %.1f-%.1f s after the person moved out of the +-%g deg band.', ...
            numel(faceMoves), lagRange(L, c), lagRange(L, c, true), c.FACE_USER_KEEP_DEG);
        lines{end + 1} = sprintf('The person was within +-%g deg for %.0f %% of the time after the first turn, and in the camera''s view for %.0f %%.', ...
            c.FACE_USER_KEEP_DEG, 100 * mean(b(L.t > faceMoves(1).t1) <= c.FACE_USER_KEEP_DEG), 100 * mean(inView));
        lines{end + 1} = sprintf('Largest bearing seen: %.0f deg; final bearing %.0f deg.', max(b), L.userBearing(end));
        lines{end + 1} = sprintf('Turn overshoot: %s deg (target vs real).', strjoin(arrayfun(@(q) sprintf('%+.1f', abs(q.turned) - q.target), faceMoves, 'UniformOutput', false), ', '));
        key = sprintf('%d turns, %.0f %% facing', numel(faceMoves), 100 * mean(b(L.t > faceMoves(1).t1) <= c.FACE_USER_KEEP_DEG));
    case 'nav'
        res = L.navResults;
        trip = m([m.t0] <= res{1, 1});                    % the moves of the trip to the cup only
        turns = sum(ismember({trip.dir}, {'left', 'right'}));
        drives = sum(strcmp({trip.dir}, 'forward'));
        cup = L.world.boxes(strcmp({L.world.boxes.label}, 'cup')).rect;
        iArr = find(L.t >= res{1, 1}, 1);
        gap = boxGap(L.x(iArr) + p.sonars(1).offset * cos(L.th(iArr)), L.y(iArr) + p.sonars(1).offset * sin(L.th(iArr)), cup);
        lines{end + 1} = sprintf('`go to the cup`: %s at t = %.1f s, using %d turns and %d drives.', res{1, 3}, res{1, 1}, turns, drives);
        lines{end + 1} = sprintf('Real gap from the front sonar to the cup at arrival: **%.1f cm** (aim: NAV_STANDOFF_M = %.0f cm).', 100 * gap, 100 * c.NAV_STANDOFF_M);
        if size(res, 1) >= 2
            lines{end + 1} = sprintf('`go home`: %s at t = %.1f s. Real distance from the start: **%.1f cm**.', res{2, 3}, res{2, 1}, ...
                100 * hypot(L.x(end) - L.x(1), L.y(end) - L.y(1)));
        end
        lines{end + 1} = sprintf('Largest error of the robot''s own position estimate during the run: %.1f cm (encoder calibration 3 %% off).', ...
            100 * max(hypot(L.x - L.ex, L.y - L.ey)));
        found = L.objects([L.objects.n] >= 2);
        lines{end + 1} = sprintf('Objects on its map: %s.', strjoin(arrayfun(@(o) sprintf('%s (%d sightings, %.0f cm from the real one)', o.label, o.n, ...
            100 * mapError(o, L.world)), found, 'UniformOutput', false), '; '));
        key = sprintf('cup gap %.1f cm, home %.1f cm', 100 * gap, 100 * hypot(L.x(end) - L.x(1), L.y(end) - L.y(1)));
end
end

function g = trueGap(L, i, p)
s = p.sonars(1);
g = sc_ray(L.x(i) + s.offset * cos(L.th(i)), L.y(i) + s.offset * sin(L.th(i)), L.th(i), L.world);
end

function n = spikes(L)
f = L.sonarFilt(:, 1);
n = sum(diff([0; abs(diff(f)) > 0.10]) == 1) / 2;
n = round(n);
end

function d = boxGap(x, y, q)
d = hypot(max([q(1) - x, 0, x - q(3)]), max([q(2) - y, 0, y - q(4)]));
end

function e = mapError(o, w)
e = inf;
for b = 1:numel(w.boxes)
    if strcmp(w.boxes(b).label, o.label)
        q = w.boxes(b).rect;
        e = min(e, hypot(o.x - (q(1) + q(3)) / 2, o.y - (q(2) + q(4)) / 2));
    end
end
end

function v = lagRange(L, c, upper)
% Seconds from the person leaving the "facing" band to the turn that follows.
if nargin < 3, upper = false; end
m = L.moves(strcmp({L.moves.source}, 'face'));
lags = [];
for q = m
    i = find(L.t <= q.t0 & abs(L.userBearing) <= c.FACE_USER_KEEP_DEG, 1, 'last');
    if isempty(i), i = 1; end
    lags(end + 1) = q.t0 - L.t(i); %#ok<AGROW>
end
if upper, v = max(lags); else, v = min(lags); end
end

function s = overOrBefore(d)
if d < 0, s = 'over'; else, s = 'before'; end
end

function s = yesno(v)
if v, s = 'yes'; else, s = 'no'; end
end

function r = relative(f)
here = fileparts(fileparts(mfilename('fullpath')));
r = strrep(erase(f, [here filesep]), '\', '/');
r = regexprep(r, '^digital_twin/\.\./', '');
end
