/*
 * pyArchimate for Archi - shared logic of the Auto-Route and Auto-Layout scripts.
 *
 * Collects the selected views, runs `python -m pyArchimate.bridge run` on them, checks the
 * answer and applies it. Every coordinate conversion happens in Python; this file only
 * collects, sends, checks identifiers and assigns (research R-2).
 *
 * Contract: specs/021-jarchi-layout-bridge/contracts/jarchi-scripts.md (protocol 1).
 * Requires: Archi >= 5.8, jArchi >= 1.12 (GraalJS), pyArchimate with bridge protocol 1.
 *
 * Functions marked "jArchi" touch the Archi model or Java; the others are pure.
 */

var PYA_PROTOCOL = 1;
var PYA_MIN_VERSION = "2.5.0";
var PYA_DOCS = "https://github.com/pyArchimate/pyArchimate/blob/master/docs/guides/jarchi-getting-started.rst";
var PYA_NODE_KINDS = { "diagram-model-group": "group", "diagram-model-note": "note", "diagram-model-reference": "reference" };
var PYA_ROUTING_KEYS = ["node_clearance", "min_segment_gap", "min_turn_segment", "reduce_crossings", "crossing_penalty"];

/* ------------------------------------------------------------------ pure helpers */

function pyaIsNumber(v) {
    return typeof v === "number" && isFinite(v);
}

/** Settings problems, as user-facing sentences (empty when everything is valid). */
function pyaValidateSettings(s) {
    var errors = [];
    if (!pyaIsNumber(s.TIMEOUT_SECONDS) || s.TIMEOUT_SECONDS <= 0) {
        errors.push("TIMEOUT_SECONDS must be a number greater than 0 (got " + s.TIMEOUT_SECONDS + ").");
    }
    if (!pyaIsNumber(s.GRID_SIZE) || s.GRID_SIZE < 10 || s.GRID_SIZE > 1000) {
        errors.push("GRID_SIZE must be a number from 10 to 1000 (got " + s.GRID_SIZE + ").");
    }
    if (s.LAYER_DIRECTION !== "vertical" && s.LAYER_DIRECTION !== "horizontal") {
        errors.push("LAYER_DIRECTION must be \"vertical\" or \"horizontal\" (got " + s.LAYER_DIRECTION + ").");
    }
    if (typeof s.CROSSING_ORDERING !== "boolean") {
        errors.push("CROSSING_ORDERING must be true or false (got " + s.CROSSING_ORDERING + ").");
    }
    if (typeof s.ROUTING !== "object" || s.ROUTING === null) {
        errors.push("ROUTING must be an object such as { node_clearance: 25 }.");
    } else {
        Object.keys(s.ROUTING).forEach(function (k) {
            if (PYA_ROUTING_KEYS.indexOf(k) < 0) {
                errors.push("ROUTING." + k + " is not a routing option (allowed: " + PYA_ROUTING_KEYS.join(", ") + ").");
            }
        });
    }
    if (typeof s.PYTHON !== "string") {
        errors.push("PYTHON must be a text between quotes, e.g. \"/usr/local/bin/python3\".");
    }
    return errors;
}

/** Interpreter commands to try, as argument arrays (research R-7). */
function pyaPythonCandidates(python, isWindows) {
    if (python && python.trim() !== "") {
        return [[python.trim()]];
    }
    return isWindows ? [["py", "-3"], ["python"], ["python3"]] : [["python3"], ["python"]];
}

/** Request settings from the user settings. */
function pyaRequestSettings(s, defaultSize) {
    var settings = { grid_size: s.GRID_SIZE, layer_direction: s.LAYER_DIRECTION };
    // Only sent when it differs from the Python default (true): pyArchimate 2.5.x speaks the
    // same protocol but rejects the unknown setting, so the default must not be sent.
    if (s.CROSSING_ORDERING === false) {
        settings.crossing_ordering = false;
    }
    if (Object.keys(s.ROUTING).length > 0) {
        settings.routing = s.ROUTING;
    }
    if (defaultSize) {
        settings.default_size = defaultSize;
    }
    return settings;
}

function pyaIsInt(v) {
    return typeof v === "number" && Math.floor(v) === v;
}

/**
 * Check one view result against the collected view before anything is applied (FR-009).
 * Returns null when it can be applied, else the reason.
 */
function pyaCheckViewResult(vr, collected) {
    var i, j, item, bp;
    for (i = 0; i < vr.nodes.length; i++) {
        item = vr.nodes[i];
        if (!collected.nodesById[item.id]) return "result does not match view (unknown node " + item.id + ")";
        var b = item.bounds;
        if (!(pyaIsInt(b.x) && pyaIsInt(b.y) && pyaIsInt(b.width) && pyaIsInt(b.height)) || b.width < 1 || b.height < 1) {
            return "result does not match view (bad bounds for " + item.id + ")";
        }
    }
    for (i = 0; i < vr.connections.length; i++) {
        item = vr.connections[i];
        if (!collected.connsById[item.id]) return "result does not match view (unknown connection " + item.id + ")";
        for (j = 0; j < item.bendpoints.length; j++) {
            bp = item.bendpoints[j];
            if (!(pyaIsInt(bp.startX) && pyaIsInt(bp.startY) && pyaIsInt(bp.endX) && pyaIsInt(bp.endY))) {
                return "result does not match view (bad bendpoint for " + item.id + ")";
            }
        }
    }
    return null;
}

/**
 * Group warnings that differ only by connection id ("connection id-… routed with node clearance
 * relaxed to 0", one per connection and per routing pass) into one line with a count.
 */
function pyaGroupWarnings(warnings) {
    var groups = {}, order = [];
    warnings.forEach(function (w) {
        var key = String(w).replace(/^auto_route( pass)?: /, "").replace(/\bid-[A-Za-z0-9_-]+/g, "\u2026");
        var id = (String(w).match(/\bid-[A-Za-z0-9_-]+/) || [null])[0];
        if (!groups[key]) { groups[key] = {}; order.push(key); }
        if (id) groups[key][id] = true; else groups[key]["_"] = true;
    });
    return order.map(function (key) {
        var n = Object.keys(groups[key]).length;
        if (key === "connection \u2026 routed with node clearance relaxed to 0") {
            return "note: " + n + " connection" + (n > 1 ? "s run" : " runs") +
                " close to other boxes (little free space around them)";
        }
        if (key.indexOf("connection \u2026 ") === 0) {
            return "note: " + n + " connection" + (n > 1 ? "s" : "") + key.substring("connection \u2026".length);
        }
        return "note: " + key;
    });
}

/** One console line per view (data-model "Run report"). */
function pyaReportLine(name, outcome) {
    if (outcome.status === "updated") {
        return name + ": updated (" + outcome.nodes + " nodes, " + outcome.connections + " connections)";
    }
    if (outcome.status === "unchanged") return name + ": unchanged";
    return name + ": " + outcome.status + " - " + outcome.reason;
}

function pyaSummary(outcomes) {
    var counts = { updated: 0, unchanged: 0, skipped: 0, failed: 0 };
    outcomes.forEach(function (o) { counts[o.status] = (counts[o.status] || 0) + 1; });
    return counts.updated + " updated, " + counts.unchanged + " unchanged, " + counts.skipped + " skipped, " +
        counts.failed + " failed";
}

/* ------------------------------------------------------------------ jArchi: selection and collection */

/** JS array from a JS array, a Java list or a jArchi collection (none of the last two has .map). */
function pyaToArray(x) {
    if (x === null || x === undefined) return [];
    // A Java list reports Array.isArray() === true under GraalJS (spike 2026-12-06): convert it first.
    if (typeof Java !== "undefined" && Java.isJavaObject(x) && typeof x.size === "function") {
        return Java.from(x);
    }
    if (Array.isArray(x)) return x;
    var out = [];
    if (typeof x.each === "function") {
        x.each(function (o) { out.push(o); });
        return out;
    }
    return out;
}

/** Every view under a folder: find(), else a recursive children() walk (folder spike pending). jArchi. */
function pyaViewsInFolder(folder) {
    var views = [];
    try {
        $(folder).find("archimate-diagram-model").each(function (v) { views.push(v); });
    } catch (e) {
        views = [];
    }
    if (views.length) return views;
    (function walk(f) {
        $(f).children().each(function (c) {
            if (c.type === "folder") walk(c);
            else if (/-model$/.test(c.type)) views.push(c);
        });
    })(folder);
    return views;
}

/** Views to process plus views reported as skipped (research R-8). jArchi. */
function pyaResolveViews(sel) {
    var views = [], skipped = [], seen = {};
    function add(v) {
        if (!v || seen[v.id]) return;
        seen[v.id] = true;
        if (v.type === "archimate-diagram-model") views.push(v);
        else skipped.push({ view: v, reason: "only ArchiMate views can be processed (" + v.type + ")" });
    }
    $(sel).each(function (o) {
        if (o.type === "archimate-diagram-model" || o.type === "sketch-model" || o.type === "canvas-model") {
            add(o);
        } else if (o.type === "folder") {
            pyaViewsInFolder(o).forEach(add);
        } else if (o.view) {
            add(o.view); // diagram object in an open view: .view confirmed by spike 2026-12-06
        }
    });
    return { views: views, skipped: skipped };
}

/**
 * Node kind of a diagram object, or null for anything that is not a node with bounds:
 * children() also returns the view's connections (Archi 2026-12-06), whose type is the
 * relationship type ("serving-relationship") or "diagram-model-connection".
 */
function pyaKindOf(obj) {
    var t = String(obj.type);
    if (t === "diagram-model-connection" || /-relationship$/.test(t)) return null;
    var b;
    try { b = obj.bounds; } catch (e) { return null; }
    if (!b || b.x === undefined) return null;
    if (PYA_NODE_KINDS[t]) return PYA_NODE_KINDS[t];
    return obj.concept ? "element" : null;
}

function pyaCollectConnection(c, collected) {
    var rel = c.concept ? c.concept : null;
    collected.connsById[c.id] = c;
    collected.desc.connections.push({
        id: c.id,
        source: c.source.id,
        target: c.target.id,
        relationship_id: rel ? rel.id : null,
        relationship_type: rel ? rel.type : null,
        bendpoints: pyaToArray(c.relativeBendpoints).map(function (bp) {
            return { startX: bp.startX, startY: bp.startY, endX: bp.endX, endY: bp.endY };
        })
    });
}

/** Nodes in Archi document order (parent first), then each node's source connections (R-11). jArchi. */
function pyaCollectView(view) {
    var collected = { view: view, nodesById: {}, connsById: {}, desc: { id: view.id, name: view.name, nodes: [], connections: [] } };
    var outgoing = [];
    function walk(owner, parentId) {
        $(owner).children().each(function (o) {
            var kind = pyaKindOf(o);
            if (!kind) return;
            var b = o.bounds;
            collected.nodesById[o.id] = o;
            collected.desc.nodes.push({
                id: o.id,
                kind: kind,
                element_id: kind === "element" ? o.concept.id : null,
                element_type: kind === "element" ? o.concept.type : null,
                name: o.name || "",
                parent: parentId,
                bounds: { x: b.x, y: b.y, width: b.width, height: b.height }
            });
            outgoing.push(o);
            walk(o, o.id);
        });
    }
    walk(view, null);
    var conns = [];
    outgoing.forEach(function (o) {
        $(o).outRels().each(function (c) { conns.push(c); });
    });
    // Leave out connections attached to objects that are not sent (images and other
    // non-node objects): the bridge would refuse the whole view for an unknown end.
    var known = {};
    conns.forEach(function (c) { known[c.id] = true; });
    var dropped = true;
    while (dropped) {
        dropped = false;
        conns = conns.filter(function (c) {
            var ok = (collected.nodesById[c.source.id] || known[c.source.id]) &&
                (collected.nodesById[c.target.id] || known[c.target.id]);
            if (!ok) { delete known[c.id]; dropped = true; }
            return ok;
        });
    }
    conns.forEach(function (c) { pyaCollectConnection(c, collected); });
    return collected;
}

/**
 * Archi's default figure size from the preferences, or null (the bridge then uses 120 x 55).
 * Spike 2026-12-06: ArchiPlugin.PREFERENCES does not exist and the store returns 0 for these
 * keys, so this normally returns null; Archi writes explicit sizes, so -1 sizes are rare. jArchi.
 */
function pyaReadDefaultSize() {
    try {
        var AP = Java.type("com.archimatetool.editor.ArchiPlugin");
        var store = AP.PREFERENCES ? AP.PREFERENCES : AP.getInstance().getPreferenceStore();
        var w = store.getInt("defaultFigureWidth"), h = store.getInt("defaultFigureHeight");
        return w > 0 && h > 0 ? { width: w, height: h } : null;
    } catch (e) {
        return null;
    }
}

/* ------------------------------------------------------------------ jArchi: running Python */

var PyaFiles = Java.type("java.nio.file.Files");
var PyaString = Java.type("java.lang.String");

function pyaIsWindows() {
    return String(Java.type("java.lang.System").getProperty("os.name")).toLowerCase().indexOf("win") === 0;
}

function pyaTempFile(suffix) {
    return PyaFiles.createTempFile("pyarchimate-", suffix);
}

function pyaReadText(path) {
    return String(new PyaString(PyaFiles.readAllBytes(path), "UTF-8"));
}

/** Run argv with inputText on stdin; stdout/stderr go to temp files (research R-1). jArchi. */
function pyaRunProcess(argv, inputText, timeoutSeconds, keepFiles) {
    var TimeUnit = Java.type("java.util.concurrent.TimeUnit");
    var ProcessBuilder = Java.type("java.lang.ProcessBuilder");
    var inF = pyaTempFile("-request.json"), outF = pyaTempFile("-response.json"), errF = pyaTempFile("-stderr.txt");
    var result = { exitCode: null, stdout: "", stderr: "", timedOut: false, files: [inF, outF, errF] };
    try {
        PyaFiles.write(inF, new PyaString(inputText).getBytes("UTF-8"));
        var pb = new ProcessBuilder(Java.to(argv, "java.lang.String[]"));
        pb.redirectInput(inF.toFile());
        pb.redirectOutput(outF.toFile());
        pb.redirectError(errF.toFile());
        var p = pb.start();
        if (!p.waitFor(Math.round(timeoutSeconds * 1000), TimeUnit.MILLISECONDS)) {
            p.destroyForcibly();
            result.timedOut = true;
        } else {
            result.exitCode = p.exitValue();
        }
        result.stdout = pyaReadText(outF);
        result.stderr = pyaReadText(errF);
    } catch (e) {
        result.stderr = String(e);
    } finally {
        if (!keepFiles) result.files.forEach(function (f) { PyaFiles.deleteIfExists(f); });
    }
    return result;
}

/** First interpreter that runs the bridge with protocol 1, or {error}. jArchi. */
function pyaFindPython(settings) {
    var tried = [];
    var candidates = pyaPythonCandidates(settings.PYTHON, pyaIsWindows());
    for (var i = 0; i < candidates.length; i++) {
        var argv = candidates[i];
        var r = pyaRunProcess(argv.concat(["-m", "pyArchimate.bridge", "version"]), "", 30, false);
        if (r.exitCode === 0) {
            try {
                var v = JSON.parse(r.stdout);
                if (v.protocol === PYA_PROTOCOL) return { argv: argv, version: v.pyarchimate_version };
                return {
                    error: "pyArchimate " + v.pyarchimate_version + " found (bridge protocol " + v.protocol + "); protocol " +
                        PYA_PROTOCOL + " (pyArchimate >= " + PYA_MIN_VERSION + ") is required. Run:\n" +
                        argv.join(" ") + " -m pip install -U pyArchimate"
                };
            } catch (e) {
                tried.push(argv.join(" ") + " (unexpected answer)");
                continue;
            }
        }
        var why = r.stderr.indexOf("No module named") >= 0 ? "pyArchimate not installed there" : "could not start";
        tried.push(argv.join(" ") + " (" + why + ")");
    }
    return {
        error: "pyArchimate could not be started. Tried: " + tried.join("; ") + ".\n\nSet PYTHON in " +
            "pyarchimate-settings.js to the full path of the Python that has pyArchimate installed.\nSee " + PYA_DOCS
    };
}

/* ------------------------------------------------------------------ jArchi: applying */

/** Parent-first, parent-relative bounds (layout only). jArchi. */
function pyaApplyBounds(vr, collected) {
    vr.nodes.forEach(function (item) {
        var b = item.bounds;
        collected.nodesById[item.id].bounds = { x: b.x, y: b.y, width: b.width, height: b.height };
    });
}

/** Replace each returned connection's bendpoints, in order. jArchi. */
function pyaApplyRoutes(vr, collected) {
    vr.connections.forEach(function (item) {
        var c = collected.connsById[item.id];
        c.deleteAllBendpoints();
        item.bendpoints.forEach(function (bp, i) {
            c.addRelativeBendpoint({ startX: bp.startX, startY: bp.startY, endX: bp.endX, endY: bp.endY }, i);
        });
    });
}

/* ------------------------------------------------------------------ jArchi: main flow */

function pyaCurrentSettings() {
    return {
        PYTHON: typeof PYTHON === "undefined" ? "" : PYTHON,
        TIMEOUT_SECONDS: typeof TIMEOUT_SECONDS === "undefined" ? 300 : TIMEOUT_SECONDS,
        GRID_SIZE: typeof GRID_SIZE === "undefined" ? 80 : GRID_SIZE,
        LAYER_DIRECTION: typeof LAYER_DIRECTION === "undefined" ? "vertical" : LAYER_DIRECTION,
        CROSSING_ORDERING: typeof CROSSING_ORDERING === "undefined" ? true : CROSSING_ORDERING,
        ROUTING: typeof ROUTING === "undefined" ? {} : ROUTING,
        KEEP_TEMP_FILES: typeof KEEP_TEMP_FILES === "undefined" ? false : KEEP_TEMP_FILES,
        ASK_BEFORE_RUN: typeof ASK_BEFORE_RUN === "undefined" ? false : ASK_BEFORE_RUN
    };
}

/** ASK_BEFORE_RUN dialog (layout only). Returns false when the user cancels. jArchi. */
function pyaAskSettings(s) {
    var grid = window.prompt("Grid size in pixels (bigger = more space between nodes):", String(s.GRID_SIZE));
    if (grid === null) return false;
    var direction = window.prompt("Layer direction (vertical or horizontal):", s.LAYER_DIRECTION);
    if (direction === null) return false;
    s.GRID_SIZE = Number(grid);
    s.LAYER_DIRECTION = String(direction).trim();
    return true;
}

function pyaFail(message) {
    console.error("pyArchimate: " + message);
    window.alert(message);
}

function pyaCallBridge(python, request, s) {
    var r = pyaRunProcess(python.argv.concat(["-m", "pyArchimate.bridge", "run"]), JSON.stringify(request), s.TIMEOUT_SECONDS, s.KEEP_TEMP_FILES);
    if (s.KEEP_TEMP_FILES) console.log("pyArchimate: files kept: " + r.files.join(", "));
    if (r.timedOut) {
        return { error: "pyArchimate did not finish in " + s.TIMEOUT_SECONDS + " s. Nothing was changed.\n" +
            "Increase TIMEOUT_SECONDS in pyarchimate-settings.js or process fewer views." };
    }
    var resp;
    try {
        resp = JSON.parse(r.stdout);
    } catch (e) {
        var tail = r.stderr.split("\n").slice(-8).join("\n");
        return { error: "pyArchimate failed (exit code " + r.exitCode + "). Nothing was changed.\n\n" + tail };
    }
    if (resp.status !== "ok" || resp.protocol !== PYA_PROTOCOL) {
        var err = resp.error || { message: "unexpected protocol " + resp.protocol };
        return { error: "pyArchimate refused the request: " + err.message + "\nNothing was changed." };
    }
    return { response: resp };
}

function pyaApplyAll(resp, collectedById, operation) {
    var outcomes = [];
    resp.views.forEach(function (vr) {
        var col = collectedById[vr.id];
        var name = col ? col.view.name : vr.id;
        if (vr.status !== "updated") {
            outcomes.push({ name: name, status: vr.status, reason: vr.reason });
            return;
        }
        var problem = col ? pyaCheckViewResult(vr, col) : "result does not match view";
        if (problem) {
            outcomes.push({ name: name, status: "failed", reason: problem });
            return;
        }
        try {
            if (operation === "layout") pyaApplyBounds(vr, col);
            pyaApplyRoutes(vr, col);
        } catch (e) {
            // jArchi exposes no read-only flag (spike 2026-12-06): a locked model shows up here.
            outcomes.push({ name: name, status: "failed", reason: "the view could not be changed (" + e +
                "). Use Edit > Undo to revert any part already applied." });
            return;
        }
        outcomes.push({ name: name, status: "updated", nodes: vr.nodes.length, connections: vr.connections.length });
        pyaGroupWarnings(vr.warnings).forEach(function (w) { console.log("  " + name + ": " + w); });
        vr.skipped_connections.forEach(function (sc) { console.log("  " + name + ": connection " + sc.id + " left as drawn (" + sc.reason + ")"); });
    });
    return outcomes;
}

function pyaClientInfo(operation) {
    var info = { script: "pyArchimate " + (operation === "layout" ? "Auto-Layout" : "Auto-Route") };
    try {
        var release = $.process.release; // undefined on some jArchi versions (spike 2026-12-06)
        if (release) {
            info.jarchi = String(release.jArchi);
            info.archi = String(release.archi);
        }
    } catch (e) {
        // versions unavailable
    }
    return info;
}

/** Entry point of both scripts: operation is "route" or "layout". */
function runBridge(operation) {
    console.show();
    console.clear();
    var s = pyaCurrentSettings();
    if (operation === "layout" && s.ASK_BEFORE_RUN && !pyaAskSettings(s)) return;
    var errors = pyaValidateSettings(s);
    if (errors.length) return pyaFail("Invalid setting. Nothing was changed.\n\n" + errors.join("\n"));

    var resolved = pyaResolveViews(selection);
    var outcomes = resolved.skipped.map(function (sk) { return { name: sk.view.name, status: "skipped", reason: sk.reason }; });
    var collectedById = {}, descs = [];
    resolved.views.forEach(function (v) {
        var col = pyaCollectView(v);
        collectedById[v.id] = col;
        descs.push(col.desc);
    });
    if (!descs.length) {
        if (!outcomes.length) return pyaFail("Select a view (in the model tree or in an open diagram), or a folder of views, then run the script again.");
        outcomes.forEach(function (o) { console.log(pyaReportLine(o.name, o)); });
        return pyaFail("Nothing to process: " + pyaSummary(outcomes) + ".");
    }

    var python = pyaFindPython(s);
    if (python.error) return pyaFail(python.error);
    var request = {
        protocol: PYA_PROTOCOL,
        operation: operation,
        settings: pyaRequestSettings(s, pyaReadDefaultSize()),
        views: descs,
        client: pyaClientInfo(operation)
    };
    console.log("pyArchimate " + python.version + ": " + operation + " on " + descs.length + " view(s)...");
    var t0 = Date.now();
    var call = pyaCallBridge(python, request, s);
    if (call.error) return pyaFail(call.error);
    outcomes = outcomes.concat(pyaApplyAll(call.response, collectedById, operation));
    outcomes.forEach(function (o) { console.log(pyaReportLine(o.name, o)); });
    var summary = pyaSummary(outcomes) + " (" + ((Date.now() - t0) / 1000).toFixed(1) + " s)";
    console.log("pyArchimate: " + summary);
    window.alert("pyArchimate " + (operation === "layout" ? "Auto-Layout" : "Auto-Route") + ": " + summary +
        "\n\nDetails are in the Scripts console. Edit > Undo reverts the whole run.");
}
