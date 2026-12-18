function w = sc_world(sourceFile)
%SC_WORLD The desk of simplified_code.py's SimHardware: 1.6 x 1.2 m, robot starts in the middle at (0, 0).
%   w.desk = [x1 y1 x2 y2], w.boxes(k) = struct(label, rect [x1 y1 x2 y2], height). Read from the program
%   when it can be (DESK and OBJECTS in class SimHardware), else the values of 26 Nov 2026.
%   Every desk side is a drop (no walls), as in the program's simulator. w.user is the person (off the desk).

here = fileparts(mfilename('fullpath'));
if nargin < 1
    sourceFile = fullfile(here, '..', 'legacy', 'simplified_code.py');
end
w.desk = [-0.8 -0.6 0.8 0.6];
labels = {'book', 'teddy bear', 'keyboard', 'cup', 'bottle'};
rects = [0.35 -0.15 0.5 0.1; -0.5 0.25 -0.3 0.4; 0.0 -0.55 0.3 -0.45; 0.26 0.31 0.34 0.39; -0.44 -0.29 -0.36 -0.21];
heights = [0.05 0.15 0.03 0.10 0.20];
w.fromCode = false;

if ~isempty(sourceFile) && isfile(sourceFile)
    text = fileread(sourceFile);
    desk = regexp(text, 'DESK\s*=\s*\(([^)]*)\)', 'tokens', 'once');
    block = regexp(text, 'OBJECTS\s*=\s*\[(.*?)\]\s*\n', 'tokens', 'once');
    if ~isempty(desk) && ~isempty(block)
        num = '([-+]?[0-9]*\.?[0-9]+)';
        items = regexp(block{1}, ['\("([^"]+)",\s*\(' num ',\s*' num ',\s*' num ',\s*' num '\),\s*' num '\)'], 'tokens');
        if ~isempty(items)
            w.desk = str2double(strsplit(desk{1}, ','));
            labels = cellfun(@(t) t{1}, items, 'UniformOutput', false);
            rects = cell2mat(cellfun(@(t) str2double(t(2:5)), items, 'UniformOutput', false)');
            heights = cellfun(@(t) str2double(t{6}), items);
            w.fromCode = true;
        end
    end
end
w.boxes = struct('label', labels, 'rect', num2cell(rects, 2)', 'height', num2cell(heights));
w.user = [];                     % [x y] of the person, set by scenarios that need one
end
