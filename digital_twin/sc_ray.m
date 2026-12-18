function d = sc_ray(ox, oy, a, w)
%SC_RAY Distance from (ox, oy) along angle a to the nearest object box on the desk (inf if none).
%   Boxes are axis-aligned rectangles [x1 y1 x2 y2] (slab method). The desk edges are drops, not walls,
%   so a sonar beam that misses every object reads nothing (SONAR_MAX), as in the program's simulator.
dx = cos(a); dy = sin(a);
if abs(dx) < 1e-12, dx = 1e-12; end
if abs(dy) < 1e-12, dy = 1e-12; end
d = inf;
for b = 1:numel(w.boxes)
    q = w.boxes(b).rect;
    tx = ([q(1) q(3)] - ox) / dx;
    ty = ([q(2) q(4)] - oy) / dy;
    tmin = max(min(tx), min(ty));
    tmax = min(max(tx), max(ty));
    if tmax >= max(tmin, 0)
        d = min(d, max(tmin, 0));
    end
end
end
