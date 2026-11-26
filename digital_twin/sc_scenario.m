function [sc, p] = sc_scenario(name, p)
%SC_SCENARIO The digital twin's test scenarios for legacy/simplified_code.py.
%   [sc, p] = sc_scenario(name)       p = sc_params() with the scenario's changes (weak motor, battery ...)
%   [sc, p] = sc_scenario(name, p)    start from these parameters
%   sc_scenario('list') returns the names.
%
%   Desk: SimHardware's 1.6 x 1.2 m desk, origin in the middle; book ahead of the start, cup up-right.
%   Commands are typed at the given times, exactly as a person would type them into the program.
%   Every command comes after 0.5 s so the sonar scanner has readings (the real robot is long started).

names = {'drive_30cm', 'drive_30cm_timed', 'turn_90', 'turn_90_timed', 'obstacle_stop', 'edge_stop', ...
         'stuck_wheel', 'face_user', 'go_to_cup'};
if strcmp(name, 'list'), sc = names; return; end
if nargin < 2 || isempty(p), p = sc_params(); end

sc = struct('name', name, 'title', '', 'seed', 7, 'start', [0 0 0], 'duration', 5, 'commands', {{}}, ...
    'userPath', [], 'glitch', [], 'stuck', [], 'afterNav', '', 'endWhenIdle', true, 'what', '');
switch name
    case {'drive_30cm', 'drive_30cm_timed'}
        sc.start = [0 -0.05 pi / 2];
        sc.duration = 6;
        sc.commands = {0.5, 'forward 30cm'};
        p.leftStrength = 0.92;           % left motor 8 % weaker
        p.battery = 0.85;                % battery part-used
        if strcmp(name, 'drive_30cm')
            sc.title = 'forward 30cm, encoders calibrated (left motor 8 % weak, battery 85 %)';
        else
            p.useEncoders = false;
            sc.title = 'forward 30cm, NO encoder calibration: timed (same motors)';
        end
        sc.what = 'distance';
    case {'turn_90', 'turn_90_timed'}
        sc.start = [0 0 0];
        sc.duration = 4;
        sc.commands = {0.5, 'turn 90'};
        p.battery = 0.75;                % weak battery: turns are slower than the program's motor model
        if strcmp(name, 'turn_90')
            sc.title = 'turn 90, measured by the gyro (battery 75 %)';
        else
            p.useImu = false;
            sc.title = 'turn 90, NO IMU: timed from the motor model (battery 75 %)';
        end
        sc.what = 'angle';
    case 'obstacle_stop'
        sc.start = [0 0 0];              % the book is 35 cm ahead
        sc.duration = 7;
        p.sonarOutlier = 0.06;           % 6 % of pings are stray echoes
        sc.commands = {0.5, 'forward 4'; 4.0, 'forward 1'; 5.0, 'back 5cm'};
        sc.endWhenIdle = false;
        sc.title = 'forward 4 s at the book (6 % stray echoes), then forward again, then back 5cm';
        sc.what = 'obstacle';
    case 'edge_stop'
        sc.start = [0.30 -0.30 0];       % 50 cm from the right edge, nothing in the way
        sc.duration = 6;
        sc.commands = {0.5, 'forward 5'};
        sc.title = 'forward 5 s towards the right desk edge';
        sc.what = 'edge';
    case 'stuck_wheel'
        sc.start = [0 -0.05 pi / 2];
        sc.duration = 4;
        sc.commands = {0.5, 'forward 30cm'};
        sc.stuck = struct('side', 1, 'at', 1.0);
        sc.title = 'forward 30cm, the left wheel jams at t = 1.0 s';
        sc.what = 'stuck';
    case 'face_user'
        sc.start = [0 0 0];
        sc.duration = 22;
        sc.userPath = [0 1.20 -0.55; 3 1.20 -0.55; 7 0.50 -1.20; 11 0.50 -1.20; 15 -0.40 -1.15; 22 -0.40 -1.15];
        sc.commands = {0.5, 'face me on'};
        sc.endWhenIdle = false;
        sc.title = 'face me on: the person walks round the desk (camera person detection)';
        sc.what = 'face';
    case 'go_to_cup'
        sc.start = [-0.35 -0.05 -pi / 2];  % left of centre, facing away: the cup is 76 cm off, behind-right
        sc.duration = 80;
        sc.commands = {0.5, 'go to the cup'};
        sc.afterNav = 'go home';
        p.leftStrength = 0.95;           % slightly weak left motor: each leg curves a little
        p.encCalError = 0.03;            % the encoder calibration is 3 % off
        sc.title = 'go to the cup (76 cm away, out of view), then go home (left motor 5 % weak, encoder calibration 3 % off)';
        sc.what = 'nav';
    otherwise
        error('sc_scenario:name', 'Unknown scenario %s. Known: %s', name, strjoin(names, ', '));
end
end
