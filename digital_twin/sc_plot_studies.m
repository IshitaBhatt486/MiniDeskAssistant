function figs = sc_plot_studies(R, p, visible)
%SC_PLOT_STUDIES Graphs for sc_studies: repeatability (Monte Carlo), lead tuning, stopping vs speed.
%   figs = sc_plot_studies(R, p)          figs.montecarlo, figs.lead, figs.speed
%   figs = sc_plot_studies(R, p, 'off')

if nargin < 3, visible = 'on'; end
st = sc_style();

% ---------------- Monte Carlo ----------------
figs.montecarlo = figure('Name', 'Twin: repeatability', 'Color', 'w', 'Visible', visible, 'Position', [60 60 1200 520]);
layout = tiledlayout(figs.montecarlo, 1, 2, 'Padding', 'compact', 'TileSpacing', 'compact');
title(layout, sprintf('Repeatability over %d random robots (motor mismatch, battery 70-100 %%, coasting, dead zone, calibration error)', ...
    max(R.mc.trial)), 'FontWeight', 'bold');
groups = {{'drive: encoders', 'drive: timed'}, {'turn: gyro', 'turn: timed'}};
units = {'end error (cm), target 30 cm', 'end error (deg), target 90 deg'};
heads = {'forward 30cm', 'turn 90'};
for g = 1:2
    ax = nexttile(layout);
    hold(ax, 'on');
    for j = 1:2
        e = R.mc.error(R.mc.method == groups{g}{j});
        jitter = (rand(size(e)) - 0.5) * 0.35;
        colour = st.series{j};
        scatter(ax, j + jitter, e, 28, colour, 'filled', 'MarkerFaceAlpha', 0.6, 'MarkerEdgeColor', 'w');
        plot(ax, j + [-0.3 0.3], mean(e) * [1 1], '-', 'Color', st.ink, 'LineWidth', 2);
        text(ax, j + 0.33, mean(e), sprintf('mean %+.1f\nsd %.1f', mean(e), std(e)), 'FontSize', 8.5, 'Color', st.ink);
    end
    yline(ax, 0, '-', 'Color', st.muted, 'LineWidth', 1);
    xlim(ax, [0.4 2.9]); xticks(ax, 1:2); xticklabels(ax, groups{g});
    st.axes(ax, heads{g}, '', units{g});
end

% ---------------- lead tuning ----------------
figs.lead = figure('Name', 'Twin: lead tuning', 'Color', 'w', 'Visible', visible, 'Position', [60 60 1200 520]);
layout = tiledlayout(figs.lead, 1, 2, 'Padding', 'compact', 'TileSpacing', 'compact');
title(layout, 'Tuning the coasting allowances (mean and spread over random robots)', 'FontWeight', 'bold');
ax = nexttile(layout);
band(ax, 100 * R.lead.driveWheel.values, R.lead.driveWheel.mean, R.lead.driveWheel.std, st.blue, 'further wheel (what the lead corrects)');
band(ax, 100 * R.lead.drive.values, R.lead.drive.mean, R.lead.drive.std, st.orange, 'robot centre');
yline(ax, 0, '-', 'Color', st.muted, 'HandleVisibility', 'off');
xline(ax, 100 * p.code.DRIVE_LEAD_M, '--', sprintf('in the code: %.1f cm', 100 * p.code.DRIVE_LEAD_M), 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8);
st.axes(ax, sprintf('DRIVE\\_LEAD\\_M: best %.2f cm (further wheel)', 100 * R.lead.bestDriveWheel), 'DRIVE_LEAD_M (cm)', 'end error of forward 30cm (cm)');
title(ax, sprintf('DRIVE_LEAD_M: best %.2f cm (further wheel)', 100 * R.lead.bestDriveWheel), 'Interpreter', 'none');
legend(ax, 'Location', 'northeast', 'Box', 'off');
ax = nexttile(layout);
band(ax, R.lead.turn.values, R.lead.turn.mean, R.lead.turn.std, st.blue, 'turn 90');
yline(ax, 0, '-', 'Color', st.muted, 'HandleVisibility', 'off');
xline(ax, p.code.IMU_TURN_LEAD_DEG, '--', sprintf('in the code: %g deg', p.code.IMU_TURN_LEAD_DEG), 'Color', st.ink, 'HandleVisibility', 'off', 'FontSize', 8);
st.axes(ax, '', 'IMU_TURN_LEAD_DEG (deg)', 'end error of turn 90 (deg)');
title(ax, sprintf('IMU_TURN_LEAD_DEG: best %g deg', R.lead.bestTurn), 'Interpreter', 'none');
legend(ax, 'Location', 'northeast', 'Box', 'off');

% ---------------- stopping vs speed ----------------
figs.speed = figure('Name', 'Twin: stopping vs speed', 'Color', 'w', 'Visible', visible, 'Position', [60 60 1200 520]);
layout = tiledlayout(figs.speed, 1, 2, 'Padding', 'compact', 'TileSpacing', 'compact');
title(layout, 'How far past the safety limit the robot ends up, by speed (default speed 0.5)', 'FontWeight', 'bold');
S = R.speed;
ax = nexttile(layout);
plot(ax, S.speed, S.front_gap_cm, '-o', 'Color', st.blue, 'LineWidth', 2, 'MarkerFaceColor', st.blue, 'MarkerSize', 6);
hold(ax, 'on');
yline(ax, 100 * p.code.STOP_DISTANCE, '--', 'stop limit 20 cm', 'Color', st.red, 'FontSize', 8);
st.axes(ax, 'Obstacle: real gap to the book after stopping', 'speed (PWM fraction)', 'cm');
ylim(ax, [0 25]);
ax = nexttile(layout);
plot(ax, S.speed, S.centre_to_edge_cm, '-o', 'Color', st.blue, 'LineWidth', 2, 'MarkerFaceColor', st.blue, 'MarkerSize', 6, 'DisplayName', 'robot centre to edge');
hold(ax, 'on');
plot(ax, S.speed, -S.body_over_edge_cm, '-o', 'Color', st.orange, 'LineWidth', 2, 'MarkerFaceColor', st.orange, 'MarkerSize', 6, 'DisplayName', 'front of body to edge (- = over it)');
yline(ax, 0, '-', 'desk edge', 'Color', st.red, 'FontSize', 8, 'HandleVisibility', 'off');
st.axes(ax, 'Desk edge: where the robot ends up', 'speed (PWM fraction)', 'cm');
legend(ax, 'Location', 'southwest', 'Box', 'off');
end

function band(ax, x, m, s, colour, name)
hold(ax, 'on');
fill(ax, [x fliplr(x)], [m - s fliplr(m + s)], colour, 'FaceAlpha', 0.15, 'EdgeColor', 'none', 'HandleVisibility', 'off');
plot(ax, x, m, '-o', 'Color', colour, 'LineWidth', 2, 'MarkerFaceColor', colour, 'MarkerSize', 5, 'DisplayName', name);
end
