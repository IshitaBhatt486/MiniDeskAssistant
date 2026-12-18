function fig = sc_plot(L, visible)
%SC_PLOT Four graphs for one scenario run: the path on the desk plus three time plots chosen for what the
%   scenario tests (distance, angle, obstacle, edge, stuck wheel, face the user, navigation).
%   fig = sc_plot(L)            shows the figure
%   fig = sc_plot(L, 'off')     builds it hidden (for saving)

if nargin < 2, visible = 'on'; end
st = sc_style();
fig = figure('Name', ['Twin: ' L.name], 'Color', 'w', 'Visible', visible, 'Position', [60 60 1280 820]);
layout = tiledlayout(fig, 2, 2, 'Padding', 'compact', 'TileSpacing', 'compact');
title(layout, {strrep(L.name, '_', ' '), L.title}, 'FontSize', 12, 'FontWeight', 'bold', 'Interpreter', 'none');

% ---- 1. path on the desk ----
ax = nexttile(layout);
sc_draw_desk(ax, L.world, mapView(L));
plot(ax, L.x, L.y, '-', 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'real path');
plot(ax, L.ex, L.ey, '--', 'Color', st.orange, 'LineWidth', 1.5, 'DisplayName', 'robot''s own estimate');
plot(ax, L.x(1), L.y(1), 'o', 'MarkerSize', 8, 'MarkerFaceColor', 'w', 'MarkerEdgeColor', st.ink, 'DisplayName', 'start');
drawRobot(ax, L, numel(L.t), st);
if any(~isnan(L.ux))
    plot(ax, L.ux, L.uy, ':', 'Color', st.magenta, 'LineWidth', 1.5, 'DisplayName', 'person walking');
    plot(ax, L.ux(end), L.uy(end), 'o', 'MarkerSize', 10, 'MarkerFaceColor', st.magenta, 'MarkerEdgeColor', 'w', 'HandleVisibility', 'off');
end
for o = L.objects
    if o.n >= 2
        plot(ax, o.x, o.y, 'x', 'Color', st.violet, 'MarkerSize', 9, 'LineWidth', 1.5, 'HandleVisibility', 'off');
    end
end
if any([L.objects.n] >= 2)
    plot(ax, nan, nan, 'x', 'Color', st.violet, 'MarkerSize', 9, 'LineWidth', 1.5, 'DisplayName', 'object as mapped');
end
legend(ax, 'Location', 'southoutside', 'NumColumns', 3, 'Box', 'off', 'FontSize', 8);
title(ax, 'Path on the desk (top view)', 'FontWeight', 'bold', 'FontSize', 10);

t = L.t;
switch L.sc.what
    case 'distance'
        m = L.moves(1);
        i0 = m.iStart;
        travel = [0; cumsum(hypot(diff(L.x), diff(L.y)))]; travel = travel - travel(i0);
        rolled = max(abs(L.counts - L.counts(i0, :)), [], 2) * L.encMetresPerCount;
        ax = nexttile(layout);
        plot(ax, t, 100 * travel, 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'robot centre (real)');
        hold(ax, 'on');
        plot(ax, t, 100 * rolled, 'Color', st.aqua, 'LineWidth', 2, 'DisplayName', 'further wheel (encoders)');
        yline(ax, 100 * m.target, '--', 'target 30 cm', 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8);
        xline(ax, m.t1, ':', sprintf('move ends (%s)', m.how), 'Color', st.muted, 'HandleVisibility', 'off', 'FontSize', 8);
        st.axes(ax, sprintf('Distance: really %.1f cm of 30 cm', 100 * m.travel), 'time (s)', 'cm');
        legend(ax, 'Location', 'northwest', 'Box', 'off');
        ax = nexttile(layout);
        wheelPlot(ax, L, st);
        ax = nexttile(layout);
        plot(ax, t, rad2deg(L.th - L.th(1)), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'real heading change');
        hold(ax, 'on');
        plot(ax, t, rad2deg(unwrap(L.eth) - L.eth(1)), '--', 'Color', st.orange, 'LineWidth', 1.5, 'DisplayName', 'gyro / estimate');
        st.axes(ax, sprintf('Heading drift: %.1f deg (no steering correction in the program)', m.turned), 'time (s)', 'deg');
        legend(ax, 'Location', 'northwest', 'Box', 'off');
    case 'angle'
        m = L.moves(1);
        ax = nexttile(layout);
        plot(ax, t, rad2deg(L.th - L.th(1)), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'real heading');
        hold(ax, 'on');
        if L.params.useImu
            plot(ax, t, rad2deg(L.imuYaw - L.imuYaw(1)), '--', 'Color', st.aqua, 'LineWidth', 1.5, 'DisplayName', 'gyro yaw');
            yline(ax, 90 - L.params.code.IMU_TURN_LEAD_DEG, ':', sprintf('stop the motors at %g deg', 90 - L.params.code.IMU_TURN_LEAD_DEG), ...
                'Color', st.muted, 'HandleVisibility', 'off', 'FontSize', 8, 'LabelHorizontalAlignment', 'left');
        end
        yline(ax, 90, '--', 'target 90 deg', 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8, 'LabelHorizontalAlignment', 'left');
        xline(ax, m.t1, ':', sprintf('move ends (%s)', m.how), 'Color', st.muted, 'HandleVisibility', 'off', 'FontSize', 8);
        st.axes(ax, sprintf('Heading: really turned %.1f deg', m.turned), 'time (s)', 'deg');
        legend(ax, 'Location', 'southeast', 'Box', 'off');
        ax = nexttile(layout);
        wheelPlot(ax, L, st);
        ax = nexttile(layout);
        rate = [0; diff(L.th) ./ diff(t)];
        plot(ax, t, rad2deg(rate), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'real turn rate');
        hold(ax, 'on');
        model = 2 * L.params.speed * L.params.code.WHEEL_SPEED_AT_FULL / L.params.code.TRACK_WIDTH;
        yline(ax, rad2deg(model), '--', 'rate the program assumes', 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8);
        st.axes(ax, 'Turn rate', 'time (s)', 'deg/s');
    case 'obstacle'
        ax = nexttile(layout);
        P = L.pings(L.pings(:, 2) == 1, :);
        truth = frontTruth(L);
        plot(ax, P(:, 1), 100 * P(:, 3), '.', 'Color', st.muted, 'MarkerSize', 8, 'DisplayName', 'single pings');
        hold(ax, 'on');
        plot(ax, t, 100 * truth, 'Color', st.ink, 'LineWidth', 1, 'DisplayName', 'true distance');
        plot(ax, t, 100 * L.sonarFilt(:, 1), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'median of 3 + filter (used)');
        yline(ax, 100 * L.params.code.STOP_DISTANCE, '--', 'stop 20 cm', 'Color', st.red, 'HandleVisibility', 'off', ...
            'FontSize', 8, 'LabelHorizontalAlignment', 'left', 'LabelVerticalAlignment', 'bottom');
        yline(ax, 100 * (L.params.code.STOP_DISTANCE + L.params.code.START_MARGIN), ':', 'start needs > 23 cm', ...
            'Color', st.muted, 'HandleVisibility', 'off', 'FontSize', 8, 'LabelVerticalAlignment', 'top');
        ylim(ax, [0 80]);
        st.axes(ax, 'Front sonar: stray echoes are removed by the median', 'time (s)', 'cm');
        legend(ax, 'Location', 'northeast', 'Box', 'off');
        ax = nexttile(layout);
        speedPlot(ax, L, st);
        st.stops(ax, L);
        ax = nexttile(layout);
        hold(ax, 'on');
        names = {'front', 'left', 'right', 'rear'};
        for k = 1:4
            plot(ax, t, 100 * L.sonarFilt(:, k), 'Color', st.series{k}, 'LineWidth', 1.5, 'DisplayName', names{k});
        end
        st.axes(ax, 'All four sonars (as the safety rules see them)', 'time (s)', 'cm');
        legend(ax, 'Location', 'east', 'Box', 'off');
    case 'edge'
        ax = nexttile(layout);
        edgeX = L.world.desk(3);
        plot(ax, t, 100 * (edgeX - L.x), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'robot centre to edge');
        hold(ax, 'on');
        plot(ax, t, 100 * (edgeX - L.x - L.params.code.IR_MOUNT_M), 'Color', st.aqua, 'LineWidth', 2, 'DisplayName', 'front IR to edge');
        plot(ax, t, 100 * (edgeX - L.x - L.params.bodyRadius), '--', 'Color', st.orange, 'LineWidth', 1.5, 'DisplayName', 'front of body to edge');
        yline(ax, 0, '-', 'desk edge', 'Color', st.red, 'HandleVisibility', 'off', 'FontSize', 8);
        st.stops(ax, L);
        st.axes(ax, sprintf('Distance to the edge: the centre stops %.1f cm before it', 100 * (edgeX - L.x(end))), 'time (s)', 'cm');
        legend(ax, 'Location', 'northeast', 'Box', 'off');
        ax = nexttile(layout);
        stairs(ax, t, L.floorRaw(:, 1) + 0.04, 'Color', st.muted, 'LineWidth', 1.5, 'DisplayName', 'front IR raw');
        hold(ax, 'on');
        stairs(ax, t, L.floorFilt(:, 1), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'front IR after debounce');
        ylim(ax, [-0.2 1.3]); yticks(ax, [0 1]); yticklabels(ax, {'no desk', 'desk'});
        i = find(L.floorRaw(:, 1) == 0, 1);
        if ~isempty(i), xlim(ax, [t(i) - 0.3, min(t(end), t(i) + 0.5)]); end
        st.axes(ax, 'Front IR: 2 ticks (40 ms) to believe "no desk"', 'time (s)', '');
        legend(ax, 'Location', 'southwest', 'Box', 'off');
        ax = nexttile(layout);
        speedPlot(ax, L, st);
        st.stops(ax, L);
    case 'stuck'
        ax = nexttile(layout);
        plot(ax, t, L.counts(:, 1), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'left encoder');
        hold(ax, 'on');
        plot(ax, t, L.counts(:, 2), 'Color', st.orange, 'LineWidth', 2, 'DisplayName', 'right encoder');
        xline(ax, L.sc.stuck.at, ':', 'left wheel jams', 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8);
        st.stops(ax, L);
        st.axes(ax, sprintf('Encoder counts: stuck detected %.2f s after the jam', stopTime(L) - L.sc.stuck.at), 'time (s)', 'counts');
        legend(ax, 'Location', 'northwest', 'Box', 'off');
        ax = nexttile(layout);
        wheelPlot(ax, L, st);
        ax = nexttile(layout);
        plot(ax, t, rad2deg(L.th - L.th(1)), 'Color', st.blue, 'LineWidth', 2);
        st.stops(ax, L);
        st.axes(ax, 'Heading: the robot pivots on the jammed wheel until stopped', 'time (s)', 'deg');
    case 'face'
        ax = nexttile(layout);
        keep = L.params.code.FACE_USER_KEEP_DEG;
        patch(ax, [t(1) t(end) t(end) t(1)], [-keep -keep keep keep], st.aqua, 'FaceAlpha', 0.15, 'EdgeColor', 'none', ...
            'DisplayName', sprintf('"facing you" band (+-%g deg)', keep));
        hold(ax, 'on');
        plot(ax, t, L.userBearing, 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'where the person is (bearing)');
        half = L.params.code.CAMERA_HFOV_DEG / 2;
        yline(ax, [-half half], ':', 'Color', st.muted, 'HandleVisibility', 'off');
        text(ax, t(end), -half, ' camera edge', 'FontSize', 8, 'Color', st.muted, 'VerticalAlignment', 'top', 'HorizontalAlignment', 'right');
        turnStarts(ax, L, st);
        st.axes(ax, sprintf('Person''s bearing: %d turns to keep facing them', L.faceTurns(end)), 'time (s)', 'deg (+ = left)');
        legend(ax, 'Location', 'southoutside', 'Box', 'off', 'NumColumns', 3);
        ax = nexttile(layout);
        plot(ax, t, rad2deg(L.th), 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'robot heading');
        hold(ax, 'on');
        plot(ax, t, rad2deg(atan2(L.uy - L.y, L.ux - L.x)), '--', 'Color', st.magenta, 'LineWidth', 1.5, 'DisplayName', 'direction of the person');
        st.axes(ax, 'Heading follows the person in steps', 'time (s)', 'deg');
        legend(ax, 'Location', 'southwest', 'Box', 'off');
        ax = nexttile(layout);
        statePlot(ax, L, st);
    case 'nav'
        cup = L.world.boxes(strcmp({L.world.boxes.label}, 'cup')).rect;
        cupC = [(cup(1) + cup(3)) / 2, (cup(2) + cup(4)) / 2];
        ax = nexttile(layout);
        half = L.params.code.CAMERA_HFOV_DEG / 2;
        patch(ax, [t(1) t(end) t(end) t(1)], [-half -half half half], st.yellow, 'FaceAlpha', 0.15, 'EdgeColor', 'none', ...
            'DisplayName', 'in the camera''s view');
        hold(ax, 'on');
        plot(ax, t, rad2deg(angdiff(atan2(cupC(2) - L.y, cupC(1) - L.x), L.th)), 'Color', st.blue, 'LineWidth', 2, ...
            'DisplayName', 'bearing of the cup');
        yline(ax, [-1 1] * L.params.code.NAV_FACE_DEG, ':', 'Color', st.muted, 'HandleVisibility', 'off');
        navMarks(ax, L, st);
        ylim(ax, [-180 180]); yticks(ax, -180:60:180);
        st.axes(ax, 'Where the cup is: scan in 40 deg steps until it is in view, then face it', 'time (s)', 'deg (+ = left)');
        legend(ax, 'Location', 'southoutside', 'Box', 'off', 'NumColumns', 2);
        ax = nexttile(layout);
        plot(ax, t, 100 * hypot(L.x - L.ex, L.y - L.ey), 'Color', st.blue, 'LineWidth', 2);
        navMarks(ax, L, st);
        st.axes(ax, 'Position error of the robot''s own estimate', 'time (s)', 'cm');
        ax = nexttile(layout);
        plot(ax, t, rad2deg(angdiff(L.eth, L.th)), 'Color', st.blue, 'LineWidth', 2);
        navMarks(ax, L, st);
        st.axes(ax, 'Heading error of the robot''s own estimate', 'time (s)', 'deg');
end
end

% ---------------------------------------------------------------------
function view = mapView(L)
xs = [L.x; L.ex]; ys = [L.y; L.ey];
if any(~isnan(L.ux)), xs = [xs; L.ux]; ys = [ys; L.uy]; end
pad = 0.3;
view = [min(xs) - pad, max(xs) + pad, min(ys) - pad, max(ys) + pad];
d = L.world.desk;
view = [max(view(1), d(1) - 0.1), min(view(2), d(3) + 0.1), min(max(view(3), d(2) - 0.1), min(ys) - 0.15), ...
        min(view(4), d(4) + 0.1)];
end

function drawRobot(ax, L, k, st)
r = L.params.bodyRadius; a = linspace(0, 2 * pi, 40);
patch(ax, L.x(k) + r * cos(a), L.y(k) + r * sin(a), st.blue, 'FaceAlpha', 0.25, 'EdgeColor', st.blue, 'HandleVisibility', 'off');
plot(ax, L.x(k) + [0 1.4 * r * cos(L.th(k))], L.y(k) + [0 1.4 * r * sin(L.th(k))], 'Color', st.ink, 'LineWidth', 2, 'HandleVisibility', 'off');
end

function wheelPlot(ax, L, st)
plot(ax, L.t, 100 * L.vl, 'Color', st.blue, 'LineWidth', 2, 'DisplayName', 'left wheel');
hold(ax, 'on');
plot(ax, L.t, 100 * L.vr, 'Color', st.orange, 'LineWidth', 2, 'DisplayName', 'right wheel');
plot(ax, L.t, 100 * L.cmdL * L.params.code.WHEEL_SPEED_AT_FULL, ':', 'Color', st.blue, 'LineWidth', 1, 'DisplayName', 'left as commanded');
plot(ax, L.t, 100 * L.cmdR * L.params.code.WHEEL_SPEED_AT_FULL, ':', 'Color', st.orange, 'LineWidth', 1, 'DisplayName', 'right as commanded');
st.axes(ax, 'Wheel speeds: real (solid) vs what the program assumes (dotted)', 'time (s)', 'cm/s');
legend(ax, 'Location', 'southoutside', 'Box', 'off', 'NumColumns', 4);
end

function speedPlot(ax, L, st)
plot(ax, L.t, 100 * (L.vl + L.vr) / 2, 'Color', st.blue, 'LineWidth', 2);
hold(ax, 'on');
st.axes(ax, 'Forward speed', 'time (s)', 'cm/s');
end

function truth = frontTruth(L)
truth = nan(size(L.t));
s = L.params.sonars(1);
for k = 1:numel(L.t)
    ox = L.x(k) + s.offset * cos(L.th(k)); oy = L.y(k) + s.offset * sin(L.th(k));
    truth(k) = min(L.params.code.SONAR_MAX, sc_ray(ox, oy, L.th(k), L.world));
end
end

function t = stopTime(L)
t = nan;
for k = 1:size(L.events, 1)
    if startsWith(L.events{k, 2}, 'STOPPED'), t = L.events{k, 1}; return; end
end
end

function turnStarts(ax, L, st)
first = true;
for m = L.moves
    if strcmp(m.source, 'face')
        if first, vis = 'on'; else, vis = 'off'; end
        xline(ax, m.t0, '-', 'Color', st.orange, 'LineWidth', 1, 'DisplayName', 'robot turns', 'HandleVisibility', vis);
        first = false;
    end
end
end

function statePlot(ax, L, st)
states = {'off', 'waiting (busy)', 'can''t see you', 'settling', 'facing you', 'off target'};
code = zeros(size(L.t));
for k = 1:numel(L.t)
    s = L.faceState{k};
    j = find(strcmp(states, s), 1);
    if isempty(j), j = 6; end
    code(k) = j;
end
stairs(ax, L.t, code, 'Color', st.blue, 'LineWidth', 2);
yticks(ax, 1:6); yticklabels(ax, states); ylim(ax, [0.5 6.5]);
st.axes(ax, '''face me on'' state (People._keep_facing_step)', 'time (s)', '');
end

function navMarks(ax, L, st)
for k = 1:size(L.navResults, 1)
    xline(ax, L.navResults{k, 1}, '-', sprintf('%s: %s', L.navResults{k, 2}, strtok(L.navResults{k, 3}, ':(')), ...
        'Color', st.green, 'LineWidth', 1, 'FontSize', 8, 'HandleVisibility', 'off', 'LabelVerticalAlignment', 'bottom');
end
end

function d = angdiff(a, b)
d = atan2(sin(a - b), cos(a - b));
end
