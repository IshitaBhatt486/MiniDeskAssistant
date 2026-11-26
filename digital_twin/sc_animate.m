function sc_animate(L, file, options)
%SC_ANIMATE Save a scenario run as an animated GIF (and play it in a window when asked).
%   sc_animate(L, 'run.gif')                                   save the GIF
%   sc_animate(L, 'run.gif', struct('fps', 12, 'speed', 2))    play 2x faster than real time
%   sc_animate(L, '', struct('show', true))                    only play it in a window
%
%   Left: the desk from above. The robot (body, two wheels, orange heading), its four sonar beams drawn as long as
%   the filtered reading (red when within the stop distance), the IR edge sensors (green = desk, red = no desk), the
%   camera's field of view (scenarios that use the camera), the robot's OWN pose estimate (orange ring), its path
%   (blue) and estimated path (orange dots), the person and the objects it has mapped (violet x).
%   Right: the scenario's key signal with a moving cursor, and the program's state (move, sonars, IR, pose,
%   navigator step or 'face me' state, last event).
%
%   How it is drawn: MATLAB renders the still parts once (desk, objects, the signal plot) and every frame's
%   moving parts are drawn straight into the image (polygons, dots and a pre-rendered font). Rendering each
%   frame with MATLAB graphics took 3.7-11 s per frame on the development laptop; this takes milliseconds.

if nargin < 2, file = ''; end
if nargin < 3, options = struct(); end
fps = opt(options, 'fps', 12);
speed = opt(options, 'speed', 1);
show = opt(options, 'show', false);
st = sc_style();
p = L.params; c = p.code;

% ---------------- still background, rendered once ----------------
W = 1100; H = 540;
fig = figure('Visible', 'off', 'Color', 'w', 'Units', 'pixels', 'Position', [20 20 W H]);
cleanup = onCleanup(@() close(fig));
mapBox = [55 45 520 450];                                % left axes, pixels [x y w h]
ax = axes(fig, 'Units', 'pixels');
lim = animView(L, mapBox(3) / mapBox(4));
sc_draw_desk(ax, L.world, lim);
axis(ax, 'normal');
xlim(ax, lim(1:2)); ylim(ax, lim(3:4));
ax.PositionConstraint = 'innerposition'; ax.InnerPosition = mapBox;
sideBox = [660 300 410 180];
side = axes(fig, 'Units', 'pixels');
[sy, slab, extra] = keySignal(L);
plot(side, L.t, sy, 'Color', st.blue, 'LineWidth', 2);
hold(side, 'on');
for e = 1:numel(extra)
    yline(side, extra(e).value, '--', extra(e).label, 'Color', extra(e).color, 'FontSize', 8, 'LabelHorizontalAlignment', 'left');
end
st.axes(side, slab, 'time (s)', '');
xlim(side, [L.t(1) L.t(end)]);
yl = ylim(side); ylim(side, yl);
side.PositionConstraint = 'innerposition'; side.InnerPosition = sideBox;
annotation(fig, 'textbox', 'Units', 'pixels', 'Position', [20 H - 34 W - 40 30], 'String', ...
    sprintf('%s  -  %s', strrep(L.name, '_', ' '), L.title), 'EdgeColor', 'none', 'FontSize', 11, ...
    'FontWeight', 'bold', 'Interpreter', 'none', 'Color', st.ink);
bg = im2double(print(fig, '-RGBImage', '-r96'));
sx = size(bg, 2) / W; syc = size(bg, 1) / H;              % figure pixels -> image pixels
toMap = @(X, Y) deal(sx * (mapBox(1) + (X - lim(1)) / (lim(2) - lim(1)) * mapBox(3)), ...
                     syc * (H - mapBox(2) - (Y - lim(3)) / (lim(4) - lim(3)) * mapBox(4)));
toSide = @(T, V) deal(sx * (sideBox(1) + (T - L.t(1)) / (L.t(end) - L.t(1)) * sideBox(3)), ...
                      syc * (H - sideBox(2) - (V - yl(1)) / (yl(2) - yl(1)) * sideBox(4)));
mpp = (lim(2) - lim(1)) / (mapBox(3) * sx);               % metres per image pixel
font = glyphs();
[ih, iw, ~] = size(bg);
[mx0, my0] = toMap(lim(1), lim(4)); [mx1, my1] = toMap(lim(2), lim(3));
inMap = false(ih, iw);
inMap(max(1, ceil(my0)):min(ih, floor(my1)), max(1, ceil(mx0)):min(iw, floor(mx1))) = true;
outsideMap = repmat(~inMap, 1, 1, 3);
% GIF colour map: the background's own colours, every drawing colour, and those colours blended over the
% desk and white at the transparencies used, so nothing is shifted to a wrong colour.
[~, bgMap] = rgb2ind(bg, 120, 'nodither');
pix = reshape(bg, [], 3);
[u, ~, j] = unique(round(pix * 255), 'rows');
counts = accumarray(j, 1);
[~, order] = sort(counts, 'descend');
common = u(order(1:min(40, end)), :) / 255;
inks = [st.blue; st.orange; st.aqua; st.red; st.green; st.yellow; st.magenta; st.violet; st.ink; 0.30 0.33 0.38; 1 1 1];
blends = zeros(0, 3);
for under = [st.desk; 1 1 1]'
    for a = [0.18 0.30 0.45]
        blends = [blends; inks(1:8, :) * a + under' * (1 - a)]; %#ok<AGROW>
    end
end
map = unique([common; inks; blends; bgMap], 'rows', 'stable');
map = map(1:min(256, end), :);
bgIndexed = rgb2ind(bg, map, 'nodither');

% ---------------- frames ----------------
stride = max(1, round(speed * c.LOOP_HZ / fps));
frames = unique([1:stride:numel(L.t), numel(L.t)]);
if speed ~= 1, speedNote = sprintf('   (playing %gx)', speed); else, speedNote = ''; end
useCamera = any(strcmp(L.sc.what, {'face', 'nav'}));
ang = linspace(0, 2 * pi, 28);
r = p.bodyRadius;
if show
    viewer = figure('Name', ['Animation: ' L.name], 'Color', 'w', 'Position', [40 40 W H]);
    viewAx = axes(viewer, 'Position', [0 0 1 1]);
end
for n = 1:numel(frames)
    k = frames(n);
    img = bg;
    x = L.x(k); y = L.y(k); th = L.th(k);
    if useCamera
        half = deg2rad(c.CAMERA_HFOV_DEG / 2); a = th + linspace(-half, half, 12);
        cx = x + c.CAMERA_X_M * cos(th); cy = y + c.CAMERA_X_M * sin(th);
        [px, py] = toMap([cx, cx + 0.9 * cos(a)], [cy, cy + 0.9 * sin(a)]);
        img = fillPoly(img, px, py, st.yellow, 0.18);
    end
    [px, py] = toMap(L.ex(1:k), L.ey(1:k));
    img = dots(img, px(1:3:end), py(1:3:end), st.orange, 1);
    [px, py] = toMap(L.x(1:k), L.y(1:k));
    img = dots(img, px, py, st.blue, 1);
    for b = 1:4
        m = p.sonars(b);
        ox = x + m.offset * cos(th + m.angle); oy = y + m.offset * sin(th + m.angle);
        d = L.sonarFilt(k, b); if isnan(d), d = 0; end
        limit = c.STOP_DISTANCE; if b == 2 || b == 3, limit = c.SIDE_STOP_DISTANCE; end
        a = th + m.angle + linspace(-p.sonarCone, p.sonarCone, 6);
        [px, py] = toMap([ox, ox + min(d, 0.6) * cos(a)], [oy, oy + min(d, 0.6) * sin(a)]);
        if d <= limit, colour = st.red; alpha = 0.45; else, colour = st.aqua; alpha = 0.30; end
        img = fillPoly(img, px, py, colour, alpha);
    end
    if ~isnan(L.ux(k))
        [px, py] = toMap(L.ux(k) + 0.06 * cos(ang), L.uy(k) + 0.06 * sin(ang));
        img = fillPoly(img, px, py, st.magenta, 1);
        [px, py] = toMap(L.ux(k), L.uy(k) - 0.075);
        img = drawText(img, font, 'person', px - 21, py, st.ink);
    end
    for o = L.objects
        if o.n >= 2
            [px, py] = toMap(o.x, o.y);
            img = segment(img, px - 5, py - 5, px + 5, py + 5, st.violet, 2.5);
            img = segment(img, px - 5, py + 5, px + 5, py - 5, st.violet, 2.5);
        end
    end
    [px, py] = toMap(x + r * cos(ang), y + r * sin(ang));
    img = fillPoly(img, px, py, [0.30 0.33 0.38], 1);
    hw = c.TRACK_WIDTH / 2; wl = 0.03;
    for s = [1 -1]
        wx = x + s * hw * cos(th + pi / 2); wy = y + s * hw * sin(th + pi / 2);
        [ax1, ay1] = toMap(wx - wl * cos(th), wy - wl * sin(th));
        [ax2, ay2] = toMap(wx + wl * cos(th), wy + wl * sin(th));
        img = segment(img, ax1, ay1, ax2, ay2, st.ink, max(3, 0.016 / mpp));
    end
    [ax1, ay1] = toMap(x, y); [ax2, ay2] = toMap(x + 1.5 * r * cos(th), y + 1.5 * r * sin(th));
    img = segment(img, ax1, ay1, ax2, ay2, st.orange, 3.5);
    [px, py] = toMap(L.ex(k) + r * cos(ang), L.ey(k) + r * sin(ang));
    img = dots(img, px, py, st.orange, 1);
    for i = 1:2
        sgn = 3 - 2 * i;
        [px, py] = toMap(x + sgn * c.IR_MOUNT_M * cos(th) + 0.012 * cos(ang), y + sgn * c.IR_MOUNT_M * sin(th) + 0.012 * sin(ang));
        if L.floorFilt(k, i), colour = st.green; else, colour = st.red; end
        img = fillPoly(img, px, py, colour, 1);
    end
    img(outsideMap) = bg(outsideMap);                     % map drawings stay inside the map
    % side plot cursor
    [cx1, cy1] = toSide(L.t(k), yl(1)); [~, cy2] = toSide(L.t(k), yl(2));
    img = segment(img, cx1, cy1, cx1, cy2, st.orange, 1.5);
    if ~isnan(sy(k))
        [px, py] = toSide(L.t(k), min(max(sy(k), yl(1)), yl(2)));
        img = fillPoly(img, px + 5 * cos(ang), py + 5 * sin(ang), st.orange, 1);
    end
    lines = infoLines(L, k, speedNote);
    for j = 1:numel(lines)
        img = drawText(img, font, lines{j}, sx * 640, syc * (H - 225) + (j - 1) * 17, st.ink);
    end

    if show && isvalid(viewer)
        image(viewAx, img); axis(viewAx, 'off'); drawnow; pause(1 / fps);
    end
    if ~isempty(file)
        % only the pixels that differ from the background are matched to the colour map again
        changed = any(img ~= bg, 3);
        indexed = bgIndexed;
        if any(changed(:))
            pix = reshape(img, [], 3);
            indexed(changed) = rgb2ind(reshape(pix(changed(:), :), [], 1, 3), map, 'nodither');
        end
        delay = 1 / fps; if n == numel(frames), delay = 3; end
        if n == 1
            imwrite(indexed, map, file, 'gif', 'LoopCount', inf, 'DelayTime', delay);
        else
            imwrite(indexed, map, file, 'gif', 'WriteMode', 'append', 'DelayTime', delay);
        end
    end
end
end

% =====================================================================
% raster drawing
% =====================================================================
function img = fillPoly(img, xs, ys, colour, alpha)
x0 = max(1, floor(min(xs))); x1 = min(size(img, 2), ceil(max(xs)));
y0 = max(1, floor(min(ys))); y1 = min(size(img, 1), ceil(max(ys)));
if x1 < x0 || y1 < y0, return; end
[X, Y] = meshgrid(x0:x1, y0:y1);
% every shape drawn here is convex (discs, wheel bars, beam and camera fans): a point is inside when it is
% on the same side of every edge (much faster than inpolygon)
xs = xs(:); ys = ys(:);
if hypot(xs(end) - xs(1), ys(end) - ys(1)) < 1e-9, xs(end) = []; ys(end) = []; end
xn = circshift(xs, -1); yn = circshift(ys, -1);
pos = true(size(X)); neg = true(size(X));
for e = 1:numel(xs)
    cr = (xn(e) - xs(e)) * (Y - ys(e)) - (yn(e) - ys(e)) * (X - xs(e));
    pos = pos & cr >= 0; neg = neg & cr <= 0;
end
inside = pos | neg;
img = blend(img, y0:y1, x0:x1, inside * alpha, colour);
end

function img = segment(img, xa, ya, xb, yb, colour, width)
d = hypot(xb - xa, yb - ya);
if d < 1e-6, nx = 0; ny = 0; else, nx = -(yb - ya) / d * width / 2; ny = (xb - xa) / d * width / 2; end
img = fillPoly(img, [xa + nx, xb + nx, xb - nx, xa - nx], [ya + ny, yb + ny, yb - ny, ya - ny], colour, 1);
end

function img = dots(img, xs, ys, colour, rad)
ok = ~isnan(xs) & ~isnan(ys);
xs = round(xs(ok)); ys = round(ys(ok));
[h, w, ~] = size(img);
[ox, oy] = meshgrid(-rad:rad, -rad:rad);
xx = xs(:) + ox(:)'; yy = ys(:) + oy(:)';
keep = xx >= 1 & xx <= w & yy >= 1 & yy <= h;
idx = unique(sub2ind([h w], yy(keep), xx(keep)));
for ch = 0:2
    img(idx + ch * h * w) = colour(ch + 1);
end
end

function img = blend(img, rows, cols, alpha, colour)
for ch = 1:3
    region = img(rows, cols, ch);
    img(rows, cols, ch) = region .* (1 - alpha) + colour(ch) * alpha;
end
end

function img = drawText(img, font, str, x, y, colour)
% Draw str with its top-left corner at image pixel (x, y), using the pre-rendered monospace font.
x = round(x); y = round(y);
[h, w, ~] = size(img);
for i = 1:numel(str)
    code = double(str(i)) - 31;
    if code < 1 || code > numel(font.glyph), code = double('?') - 31; end
    g = font.glyph{code};
    cx = x + (i - 1) * font.advance;
    rows = y:y + size(g, 1) - 1; cols = cx:cx + size(g, 2) - 1;
    keepR = rows >= 1 & rows <= h; keepC = cols >= 1 & cols <= w;
    if ~any(keepR) || ~any(keepC), continue; end
    img = blend(img, rows(keepR), cols(keepC), g(keepR, keepC), colour);
end
end

function font = glyphs()
% A 9 pt Consolas font as alpha masks, rendered once per MATLAB session.
persistent cache
if ~isempty(cache), font = cache; return; end
chars = char(32:126);
cellW = 14; cellH = 20; n = numel(chars);
f = figure('Visible', 'off', 'Color', 'w', 'Units', 'pixels', 'Position', [10 10 cellW * n + 20 cellH + 10]);
a = axes(f, 'Units', 'pixels', 'Position', [0 0 cellW * n + 20 cellH + 10], 'Visible', 'off');
xlim(a, [0 cellW * n + 20]); ylim(a, [0 cellH + 10]);
for i = 1:n
    text(a, (i - 1) * cellW + 2, cellH, chars(i), 'FontName', 'Consolas', 'FontSize', 9, ...
        'Units', 'data', 'VerticalAlignment', 'top', 'HorizontalAlignment', 'left', 'Interpreter', 'none');
end
im = im2double(print(f, '-RGBImage', '-r96'));
close(f);
s = size(im, 2) / (cellW * n + 20);
alpha = 1 - mean(im, 3);
font.advance = 7;
font.glyph = cell(1, n);
top = round(s * 10) + 1;                       % text tops are 10 px below the figure's top edge
for i = 1:n
    c0 = round(s * ((i - 1) * cellW + 2)) + 1;
    font.glyph{i} = alpha(top:min(end, top + round(s * 16) - 1), c0:min(end, c0 + round(s * font.advance) - 1));
end
cache = font;
end

% =====================================================================
% content
% =====================================================================
function value = opt(options, name, fallback)
value = fallback;
if isfield(options, name), value = options.(name); end
end

function lim = animView(L, aspect)
% Limits around the run, with equal metres per pixel in x and y.
xs = L.x; ys = L.y;
if any(~isnan(L.ux)), xs = [xs; L.ux]; ys = [ys; L.uy]; end
d = L.world.desk;
lim = [max(min(xs) - 0.4, d(1) - 0.08), min(max(xs) + 0.4, d(3) + 0.08), ...
       min(max(min(ys) - 0.4, d(2) - 0.08), min(ys) - 0.15), min(max(ys) + 0.4, d(4) + 0.08)];
wx = lim(2) - lim(1); wy = lim(4) - lim(3);
if wx / wy < aspect
    grow = (aspect * wy - wx) / 2; lim(1:2) = lim(1:2) + [-grow grow];
else
    grow = (wx / aspect - wy) / 2; lim(3:4) = lim(3:4) + [-grow grow];
end
end

function [sy, label, extra] = keySignal(L)
c = L.params.code; st = sc_style();
extra = struct('value', {}, 'label', {}, 'color', {});
switch L.sc.what
    case {'distance', 'stuck'}
        i0 = L.moves(1).iStart;
        travel = [0; cumsum(hypot(diff(L.x), diff(L.y)))];
        sy = 100 * (travel - travel(i0)); sy(1:i0) = 0;
        label = 'Distance travelled by the centre (cm)';
        extra(1) = struct('value', 30, 'label', 'target 30 cm', 'color', st.ink);
    case 'angle'
        sy = rad2deg(L.th - L.th(1)); label = 'Heading (deg)';
        extra(1) = struct('value', 90, 'label', 'target 90 deg', 'color', st.ink);
    case 'obstacle'
        sy = 100 * L.sonarFilt(:, 1); label = 'Front sonar as the safety rule sees it (cm)';
        extra(1) = struct('value', 100 * c.STOP_DISTANCE, 'label', 'stop 20 cm', 'color', st.red);
    case 'edge'
        sy = 100 * (L.world.desk(3) - L.x); label = 'Robot centre to the desk edge (cm)';
        extra(1) = struct('value', 0, 'label', 'edge', 'color', st.red);
    case 'face'
        sy = L.userBearing; label = 'Person''s bearing from the robot (deg, + = left)';
        extra(1) = struct('value', c.FACE_USER_KEEP_DEG, 'label', '+10', 'color', st.muted);
        extra(2) = struct('value', -c.FACE_USER_KEEP_DEG, 'label', '-10', 'color', st.muted);
    otherwise
        sy = 100 * hypot(L.x - L.ex, L.y - L.ey); label = 'Robot''s position estimate error (cm)';
end
end

function lines = infoLines(L, k, speedNote)
t = L.t(k);
lines = {sprintf('t = %5.2f s%s', t, speedNote)};
if L.moveDir(k) > 0
    lines{end + 1} = sprintf('move:    %s  (wheels L %+.2f R %+.2f)', L.moveLabel{k}, L.cmdL(k), L.cmdR(k));
else
    lines{end + 1} = 'move:    none';
end
lines{end + 1} = sprintf('sonars:  front %3.0f  left %3.0f  right %3.0f  rear %3.0f cm', 100 * L.sonarFilt(k, :));
lines{end + 1} = sprintf('IR:      front %s   rear %s', yesno(L.floorFilt(k, 1)), yesno(L.floorFilt(k, 2)));
lines{end + 1} = sprintf('real:    x %+.2f  y %+.2f m  heading %4.0f deg', L.x(k), L.y(k), wrapDeg(rad2deg(L.th(k))));
lines{end + 1} = sprintf('own est: x %+.2f  y %+.2f m  heading %4.0f deg', L.ex(k), L.ey(k), rad2deg(L.eth(k)));
if ~isempty(L.navStep{k}), lines{end + 1} = ['nav:     ' clip(L.navStep{k}, 55)]; end
if strcmp(L.sc.what, 'face'), lines{end + 1} = ['face me: ' L.faceState{k}]; end
ev = find([L.events{:, 1}] <= t, 1, 'last');
if ~isempty(ev), lines{end + 1} = ['last:    ' clip(L.events{ev, 2}, 55)]; end
end

function s = clip(s, n)
if numel(s) > n, s = [s(1:n - 3) '...']; end
end

function s = yesno(v)
if v, s = 'desk'; else, s = 'NO DESK'; end
end

function d = wrapDeg(d)
d = mod(d + 180, 360) - 180;
end
