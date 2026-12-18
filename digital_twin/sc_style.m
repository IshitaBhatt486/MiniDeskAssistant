function s = sc_style()
%SC_STYLE Colours and helpers shared by the twin's graphs and animations.
%   Categorical colours in a fixed order (blue, orange, aqua, yellow, magenta, green, violet);
%   red is kept for stops and edges only.
s.blue = hex('#257de0'); s.orange = hex('#f47230'); s.aqua = hex('#00b894'); s.yellow = hex('#f2a600');
s.magenta = hex('#ee7fac'); s.green = hex('#008a17'); s.violet = hex('#6a4ce2'); s.red = hex('#ec4647');
s.ink = hex('#191919'); s.muted = hex('#666666'); s.grid = hex('#d9d9d9');
s.desk = hex('#f6f2ea'); s.deskEdge = hex('#b9ad98'); s.box = hex('#c9c3dd'); s.boxEdge = hex('#8f86b3');
s.series = {s.blue, s.orange, s.aqua, s.yellow};
s.axes = @styleAxes;
s.stops = @stopLines;
end

function c = hex(h)
c = sscanf(h(2:end), '%2x%2x%2x', [1 3]) / 255;
end

function styleAxes(ax, heading, xlab, ylab)
st = sc_style();
title(ax, heading, 'FontWeight', 'bold', 'FontSize', 10, 'Color', st.ink, 'Interpreter', 'none');
if nargin > 2 && ~isempty(xlab), xlabel(ax, xlab, 'Interpreter', 'none'); end
if nargin > 3 && ~isempty(ylab), ylabel(ax, ylab, 'Interpreter', 'none'); end
grid(ax, 'on');
ax.GridColor = st.grid; ax.GridAlpha = 1; ax.XColor = st.muted; ax.YColor = st.muted;
ax.FontSize = 9; ax.Box = 'off'; ax.LineWidth = 0.75;
end

function stopLines(ax, L)
% A thin red line, labelled, at each safety stop in the log.
st = sc_style();
for k = 1:size(L.events, 1)
    msg = L.events{k, 2};
    if startsWith(msg, 'STOPPED') || startsWith(msg, 'FELL') || startsWith(msg, 'COLLISION')
        xline(ax, L.events{k, 1}, '-', strrep(erase(msg, 'STOPPED: '), '_', ' '), 'Color', st.red, ...
            'LineWidth', 1, 'FontSize', 8, 'LabelVerticalAlignment', 'bottom', 'HandleVisibility', 'off');
    end
end
end
