function sc_draw_desk(ax, w, view)
%SC_DRAW_DESK The desk seen from above: surface, edges (drops), labelled objects, 10 cm grid.
%   view = [x1 x2 y1 y2] limits (default: the whole desk with a margin).
st = sc_style();
if nargin < 3 || isempty(view)
    view = [w.desk(1) - 0.1, w.desk(3) + 0.1, w.desk(2) - 0.1, w.desk(4) + 0.1];
end
hold(ax, 'on');
d = w.desk;
patch(ax, d([1 3 3 1]), d([2 2 4 4]), st.desk, 'EdgeColor', st.deskEdge, 'LineWidth', 1.5, 'HandleVisibility', 'off');
plot(ax, d([1 3 3 1 1]), d([2 2 4 4 2]), '--', 'Color', st.red, 'LineWidth', 0.75, 'HandleVisibility', 'off');
for b = 1:numel(w.boxes)
    q = w.boxes(b).rect;
    patch(ax, q([1 3 3 1]), q([2 2 4 4]), st.box, 'EdgeColor', st.boxEdge, 'HandleVisibility', 'off');
    text(ax, (q(1) + q(3)) / 2, q(4) + 0.012, w.boxes(b).label, 'HorizontalAlignment', 'center', ...
        'VerticalAlignment', 'bottom', 'FontSize', 7.5, 'Color', st.muted, 'Clipping', 'on');
end
axis(ax, 'equal');
xlim(ax, view(1:2)); ylim(ax, view(3:4));
ax.XTick = -2:0.2:2; ax.YTick = -2:0.2:2;
xlabel(ax, 'x (m)'); ylabel(ax, 'y (m)');
grid(ax, 'on'); ax.GridColor = st.grid; ax.GridAlpha = 0.6; ax.Layer = 'top';
ax.XColor = st.muted; ax.YColor = st.muted; ax.FontSize = 8;
end
