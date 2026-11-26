function R = sc_studies(p, trials)
%SC_STUDIES Batch studies of the twin (no animation): repeatability, lead tuning and stopping vs speed.
%   R = sc_studies()            40 random robots per method, the default parameters
%   R = sc_studies(p, trials)
%
%   R.mc       Monte Carlo: 'forward 30cm' and 'turn 90' on robots with random motor mismatch, battery,
%              coasting, dead zone, encoder calibration error and gyro bias, each with and without the sensor
%              that ends the move (encoders / gyro vs timed). Columns: method, trial, error.
%   R.lead     DRIVE_LEAD_M and IMU_TURN_LEAD_DEG swept: mean and spread of the end error -> best value.
%   R.speed    obstacle and edge stops at speeds 0.3 ... 1.0: how far inside the limit the robot ends up.

if nargin < 1 || isempty(p), p = sc_params(); end
if nargin < 2 || isempty(trials), trials = 40; end
rng(42);

% ---------------- Monte Carlo ----------------
methods = {'drive_30cm', 'drive_30cm_timed', 'turn_90', 'turn_90_timed'};
labels = {'drive: encoders', 'drive: timed', 'turn: gyro', 'turn: timed'};
mc = table('Size', [0 7], 'VariableTypes', {'string', 'double', 'double', 'double', 'double', 'double', 'double'}, ...
    'VariableNames', {'method', 'trial', 'error', 'heading_drift_deg', 'battery', 'left_strength', 'coast_tau_s'});
for t = 1:trials
    q = randomRobot(p);
    for m = 1:numel(methods)
        [sc, qq] = sc_scenario(methods{m}, q);
        qq.leftStrength = q.leftStrength; qq.rightStrength = q.rightStrength; qq.battery = q.battery;
        sc.seed = 100 + t;
        L = sc_simulate(sc, qq);
        mv = L.moves(1);
        if startsWith(methods{m}, 'drive')
            err = 100 * (mv.travel - 0.30);           % cm
        else
            err = mv.turned - 90;                     % deg
        end
        mc(end + 1, :) = {labels{m}, t, err, mv.turned * startsWith(methods{m}, 'drive'), q.battery, q.leftStrength, q.motorTauCoast}; %#ok<AGROW>
    end
end
R.mc = mc;
R.mcSummary = groupsummary(mc, 'method', {'mean', 'std', 'min', 'max'}, 'error');

% ---------------- lead tuning ----------------
driveLeads = 0:0.0025:0.02;
turnLeads = 0:1:10;
n = trials;                      % the same number of random robots as the Monte Carlo
% the encoder rule ends on the FURTHER wheel, so the centre falls short by half the wheel difference;
% the drive lead is judged on the further wheel too (what the lead is meant to correct: coasting)
both = sweep('drive_30cm', 'DRIVE_LEAD_M', driveLeads, n, p, @(mv) [100 * (mv.travel - 0.30), mv.wheelErrCm]);
R.lead.drive = pick(both, 1);
R.lead.driveWheel = pick(both, 2);
R.lead.turn = pick(sweep('turn_90', 'IMU_TURN_LEAD_DEG', turnLeads, n, p, @(mv) mv.turned - 90), 1);
[~, i] = min(abs(R.lead.drive.mean)); R.lead.bestDrive = driveLeads(i);
[~, i] = min(abs(R.lead.driveWheel.mean)); R.lead.bestDriveWheel = driveLeads(i);
[~, i] = min(abs(R.lead.turn.mean)); R.lead.bestTurn = turnLeads(i);

% ---------------- stopping vs speed ----------------
speeds = 0.3:0.1:1.0;
R.speed = table('Size', [numel(speeds) 6], 'VariableTypes', repmat({'double'}, 1, 6), ...
    'VariableNames', {'speed', 'front_gap_cm', 'inside_limit_cm', 'centre_to_edge_cm', 'body_over_edge_cm', 'fell'});
for k = 1:numel(speeds)
    q = p; q.speed = speeds(k);
    [sc, qq] = sc_scenario('obstacle_stop', q); sc.commands = sc.commands(1, :); sc.duration = 5;
    L = sc_simulate(sc, qq);
    gap = sc_ray(L.x(end) + qq.sonars(1).offset * cos(L.th(end)), L.y(end) + qq.sonars(1).offset * sin(L.th(end)), L.th(end), L.world);
    [sc, qq] = sc_scenario('edge_stop', q);
    sc.commands = {0.5, 'forward 12'}; sc.duration = 14;   % long enough to reach the edge even when slow
    E = sc_simulate(sc, qq);
    edgeGap = E.world.desk(3) - E.x(end);
    R.speed(k, :) = {speeds(k), 100 * gap, 100 * (p.code.STOP_DISTANCE - gap), 100 * edgeGap, ...
        100 * (p.bodyRadius - edgeGap), E.fell};
end
end

% ---------------------------------------------------------------------
function q = randomRobot(p)
q = p;
q.leftStrength = 0.88 + 0.12 * rand;
q.rightStrength = 0.88 + 0.12 * rand;
q.battery = 0.70 + 0.30 * rand;
q.motorTauCoast = 0.03 + 0.05 * rand;
q.motorTauUp = 0.06 + 0.04 * rand;
q.deadZone = 0.05 + 0.07 * rand;
q.encCalError = 0.02 * randn;
q.gyroBiasCalError = 0.003;
end

function s = pick(all, m)
s.values = all.values;
s.all = all.all(:, :, m);
s.mean = mean(s.all, 1);
s.std = std(s.all, 0, 1);
end

function s = sweep(name, constant, values, n, p, measure)
% s.all(trial, value, measure): every random robot is run once per value; measure returns a row of numbers.
s.values = values;
s.all = [];
for j = 1:numel(values)
    for t = 1:n
        rng(500 + t);
        q = randomRobot(p);
        q.code.(constant) = values(j);
        [sc, qq] = sc_scenario(name, q);
        qq.leftStrength = q.leftStrength; qq.rightStrength = q.rightStrength; qq.battery = q.battery;
        qq.code.(constant) = values(j);
        sc.seed = 900 + t;
        L = sc_simulate(sc, qq);
        mv = L.moves(1);
        i0 = mv.iStart; iS = mv.iSettled;
        mv.wheelErrCm = 100 * (max(abs(L.counts(iS, :) - L.counts(i0, :))) * L.encMetresPerCount / (1 + qq.encCalError) - 0.30);
        s.all(t, j, :) = measure(mv);
    end
end
end
