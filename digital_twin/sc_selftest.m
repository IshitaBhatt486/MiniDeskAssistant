function report = sc_selftest()
%SC_SELFTEST Check the twin of simplified_code.py before trusting its results. Errors if a check fails.
%   report = sc_selftest()   returns one line per check (also printed)

report = {};
p = sc_params();
check(numel(p.fromCode) >= 50, sprintf('%d constants read from legacy/simplified_code.py', numel(p.fromCode)));
w = sc_world();
check(w.fromCode && numel(w.boxes) >= 3, sprintf('desk and %d objects read from SimHardware', numel(w.boxes)));

% physics: equal motors, no dead zone -> straight line at speed x WHEEL_SPEED_AT_FULL
q = p; q.deadZone = 0; q.sonarNoise = 0; q.gyroNoise = 0; q.gyroBias = 0; q.gyroBiasCalError = 0;
[sc, q] = sc_scenario('drive_30cm', q);
q.leftStrength = 1; q.battery = 1;
L = sc_simulate(sc, q);
check(abs(L.moves(1).turned) < 0.5, sprintf('equal motors drive straight (%.2f deg)', L.moves(1).turned));
check(abs(L.moves(1).travel - 0.30) < 0.015, sprintf('forward 30cm with encoders: %.1f cm', 100 * L.moves(1).travel));
v = max((L.vl + L.vr) / 2);
check(abs(v - 0.5 * p.code.WHEEL_SPEED_AT_FULL) < 1e-3, sprintf('top speed %.4f m/s = speed x WHEEL_SPEED_AT_FULL', v));

% gyro turn lands near the angle; positive = left
[sc, q] = sc_scenario('turn_90');
L = sc_simulate(sc, q);
check(abs(L.moves(1).turned - 90) < 6, sprintf('turn 90 by gyro: %.1f deg (left = +)', L.moves(1).turned));

% safety rules
[sc, q] = sc_scenario('obstacle_stop');
L = sc_simulate(sc, q);
check(contains(strjoin(L.events(:, 2)', '|'), 'STOPPED: front obstacle'), 'front obstacle stops forward');
check(contains(strjoin(L.events(:, 2)', '|'), 'Not moving: front obstacle'), 'START_MARGIN refuses to start inside 23 cm');
check(~L.collided, 'never touches the book');
[sc, q] = sc_scenario('edge_stop');
L = sc_simulate(sc, q);
check(~L.fell && contains(strjoin(L.events(:, 2)', '|'), 'front edge detected'), 'front IR stops at the desk edge');
[sc, q] = sc_scenario('stuck_wheel');
L = sc_simulate(sc, q);
t = L.events{find(contains(L.events(:, 2), 'stuck'), 1), 1};
check(t - sc.stuck.at <= p.code.STUCK_AFTER_S + 0.1, sprintf('stuck wheel found %.2f s after the jam', t - sc.stuck.at));

% sensor filter: a sonar that keeps jumping 30+ cm and back is replaced by its closest reading
[sc, q] = sc_scenario('edge_stop');
sc.commands = {}; sc.duration = 4; sc.endWhenIdle = false;
sc.glitch = struct('sonar', 3, 'from', 0.5, 'to', 3.5, 'value', 0.5);
q.sonarOutlier = 0;
L = sc_simulate(sc, q);
check(any(L.sonarFault(:, 3)), 'bouncing right sonar is flagged by the noise filter');

% navigation reaches the cup
[sc, q] = sc_scenario('go_to_cup');
L = sc_simulate(sc, q);
check(startsWith(L.navResults{1, 3}, 'arrived'), ['go to the cup: ' L.navResults{1, 3}]);

fprintf('All %d twin checks passed.\n', numel(report));

    function check(ok, what)
        if ~ok
            error('sc_selftest:failed', 'Twin check failed: %s', what);
        end
        report{end + 1} = ['PASS  ' what];
        fprintf('PASS  %s\n', what);
    end
end
