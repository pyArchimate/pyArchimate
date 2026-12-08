/*
 * pyArchimate for Archi - settings.
 *
 * This is the only file you need to edit. It is read by "pyArchimate Auto-Route" and
 * "pyArchimate Auto-Layout" each time they run.
 */

// Full path of the Python interpreter where pyArchimate is installed.
// Leave empty to try "python3", then "py -3" (Windows), then "python".
// Examples:
//   macOS / Linux: var PYTHON = "/Users/me/.venvs/pyarchimate/bin/python";
//   Windows:       var PYTHON = "C:\\Users\\me\\.venvs\\pyarchimate\\Scripts\\python.exe";
var PYTHON = "";

// Stop pyArchimate if it has not finished after this many seconds (nothing is changed then).
// Large views take longer: a 500-node view can need about 100 s to route.
var TIMEOUT_SECONDS = 300;

// Auto-Layout: size of the layout grid, in pixels (default 80). Nodes are placed on this grid,
// so a bigger value leaves more space between them: with standard 120 x 55 boxes, 80 leaves a
// 40 px gap and 120 leaves a 120 px gap.
var GRID_SIZE = 80;

// Auto-Layout: "vertical" puts the Business layer at the top, "horizontal" puts it on the left.
var LAYER_DIRECTION = "vertical";

// Auto-Layout: order nodes inside each layer so fewer connections cross (default true).
// Set to false to keep the order in which elements come from the view.
var CROSSING_ORDERING = true;

// Advanced routing options, e.g. { node_clearance: 25, reduce_crossings: true }.
// Allowed keys: node_clearance, min_segment_gap, min_turn_segment, reduce_crossings, crossing_penalty.
var ROUTING = {};

// Keep the request/response files and print where they are (useful for bug reports).
var KEEP_TEMP_FILES = false;

// Ask for the grid size and layer direction in a dialog before each Auto-Layout run.
var ASK_BEFORE_RUN = false;
