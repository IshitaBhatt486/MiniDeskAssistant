function run_simplified_twin(options)
%RUN_SIMPLIFIED_TWIN Digital twin of legacy/simplified_code.py: self-test, every scenario, studies, outputs.
%   run_simplified_twin                                  everything (about 6 minutes on the dev laptop)
%   run_simplified_twin(struct('animations', false))     no GIFs (about 4 minutes)
%   run_simplified_twin(struct('trials', 10))            fewer random robots in the studies
%   Without the desktop app:  matlab -batch "cd digital_twin; run_simplified_twin"
%
%   Numbers and logs go to digital_twin/outputs (replaced on every run):
%     observations.md         the measured numbers of every scenario and study, with event logs
%     summary.csv             one line per scenario
%     data/<scenario>.csv     the 50 Hz log; data/<scenario>_events.txt; data/montecarlo.csv, lead_tuning.csv,
%                             stopping_vs_speed.csv
%   Figures go to media/digital_twin (with the repository's other figures):
%     graphs/<scenario>.png   four graphs per scenario, plus overview, montecarlo, lead_tuning, stopping_vs_speed
%     animations/<scenario>.gif
%   What the graphs mean: digital_twin/docs/interpretation.md. How the twin works: digital_twin/README.md.

if nargin < 1, options = struct(); end
animations = ~isfield(options, 'animations') || options.animations;
trials = 40; if isfield(options, 'trials'), trials = options.trials; end
here = fileparts(mfilename('fullpath'));
out = fullfile(here, 'outputs');
media = fullfile(here, '..', 'media', 'digital_twin');  % figures live with the repository's other figures
for sub = {'', 'data'}
    if ~isfolder(fullfile(out, sub{1})), mkdir(fullfile(out, sub{1})); end
end
for sub = {'graphs', 'animations'}
    if ~isfolder(fullfile(media, sub{1})), mkdir(fullfile(media, sub{1})); end
end
started = tic;

fprintf('Self-test...\n');
report = sc_selftest();
p = sc_params();
fprintf('Program: %s (%d constants read)\n', p.source, numel(p.fromCode));

names = sc_scenario('list');
logs = cell(size(names));
speedUp = struct('face_user', 2, 'go_to_cup', 2);
for k = 1:numel(names)
    name = names{k};
    fprintf('[%5.0f s] %s\n', toc(started), name);
    [sc, q] = sc_scenario(name, p);
    L = sc_simulate(sc, q);
    logs{k} = L;
    fig = sc_plot(L, 'off');
    exportgraphics(fig, fullfile(media, 'graphs', [name '.png']), 'Resolution', 110);
    close(fig);
    saveData(L, fullfile(out, 'data'));
    if animations
        s = 1; if isfield(speedUp, name), s = speedUp.(name); end
        sc_animate(L, fullfile(media, 'animations', [name '.gif']), struct('fps', 12, 'speed', s));
    end
end
fig = overview(logs);
exportgraphics(fig, fullfile(media, 'graphs', 'overview.png'), 'Resolution', 110);
close(fig);

fprintf('[%5.0f s] studies (%d random robots)...\n', toc(started), trials);
R = sc_studies(p, trials);
figs = sc_plot_studies(R, p, 'off');
exportgraphics(figs.montecarlo, fullfile(media, 'graphs', 'montecarlo.png'), 'Resolution', 110);
exportgraphics(figs.lead, fullfile(media, 'graphs', 'lead_tuning.png'), 'Resolution', 110);
exportgraphics(figs.speed, fullfile(media, 'graphs', 'stopping_vs_speed.png'), 'Resolution', 110);
close([figs.montecarlo, figs.lead, figs.speed]);
writetable(R.mc, fullfile(out, 'data', 'montecarlo.csv'));
writetable(R.speed, fullfile(out, 'data', 'stopping_vs_speed.csv'));
lead = table([R.lead.drive.values'; nan(numel(R.lead.turn.values) - numel(R.lead.drive.values), 1)], ...
    [R.lead.driveWheel.mean'; nan(numel(R.lead.turn.values) - numel(R.lead.drive.values), 1)], ...
    [R.lead.drive.mean'; nan(numel(R.lead.turn.values) - numel(R.lead.drive.values), 1)], ...
    R.lead.turn.values', R.lead.turn.mean', R.lead.turn.std', 'VariableNames', ...
    {'drive_lead_m', 'further_wheel_error_cm', 'centre_error_cm', 'turn_lead_deg', 'turn_error_deg', 'turn_error_sd_deg'});
writetable(lead, fullfile(out, 'data', 'lead_tuning.csv'));

sc_observations(out, logs, R, p, report);
fprintf('[%5.0f s] done. Results in %s\n', toc(started), out);
end

% ---------------------------------------------------------------------
function saveData(L, folder)
T = table(L.t, L.x, L.y, rad2deg(L.th), L.ex, L.ey, rad2deg(L.eth), L.cmdL, L.cmdR, L.vl, L.vr, ...
    rad2deg(L.imuYaw), L.sonarFilt(:, 1), L.sonarFilt(:, 2), L.sonarFilt(:, 3), L.sonarFilt(:, 4), ...
    L.floorFilt(:, 1), L.floorFilt(:, 2), L.counts(:, 1), L.counts(:, 2), L.userBearing, L.moveLabel, L.blocked, ...
    'VariableNames', {'time_s', 'x_m', 'y_m', 'heading_deg', 'est_x_m', 'est_y_m', 'est_heading_deg', ...
    'motor_left', 'motor_right', 'wheel_left_mps', 'wheel_right_mps', 'gyro_yaw_deg', 'sonar_front_m', ...
    'sonar_left_m', 'sonar_right_m', 'sonar_rear_m', 'ir_front_desk', 'ir_rear_desk', 'encoder_left', ...
    'encoder_right', 'person_bearing_deg', 'move', 'blocked'});
writetable(T, fullfile(folder, [L.name '.csv']));
lines = strings(size(L.events, 1), 1);
for k = 1:size(L.events, 1), lines(k) = sprintf('%7.2f s  %s', L.events{k, 1}, L.events{k, 2}); end
writelines([string(L.title); ""; lines], fullfile(folder, [L.name '_events.txt']));
end

function fig = overview(logs)
st = sc_style();
fig = figure('Visible', 'off', 'Color', 'w', 'Position', [40 40 1400 900]);
layout = tiledlayout(fig, 3, 3, 'Padding', 'compact', 'TileSpacing', 'compact');
title(layout, 'Every scenario: real path (blue), the robot''s own estimate (orange dashed), end pose', 'FontWeight', 'bold');
for k = 1:numel(logs)
    L = logs{k};
    ax = nexttile(layout);
    sc_draw_desk(ax, L.world);
    plot(ax, L.x, L.y, 'Color', st.blue, 'LineWidth', 2);
    plot(ax, L.ex, L.ey, '--', 'Color', st.orange, 'LineWidth', 1.2);
    if any(~isnan(L.ux)), plot(ax, L.ux, L.uy, ':', 'Color', st.magenta, 'LineWidth', 1.2); end
    r = L.params.bodyRadius; a = linspace(0, 2 * pi, 30);
    patch(ax, L.x(end) + r * cos(a), L.y(end) + r * sin(a), st.blue, 'FaceAlpha', 0.3, 'EdgeColor', st.blue);
    plot(ax, L.x(end) + [0 1.5 * r * cos(L.th(end))], L.y(end) + [0 1.5 * r * sin(L.th(end))], 'Color', st.ink, 'LineWidth', 2);
    if any(~isnan(L.uy)), ylim(ax, [min(L.uy) - 0.1, L.world.desk(4) + 0.1]); end
    title(ax, strrep(L.name, '_', ' '), 'FontSize', 10);
end
end
