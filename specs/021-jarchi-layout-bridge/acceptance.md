# Acceptance log: feature 021 (jArchi layout bridge)

Manual runs in Archi (quickstart.md §6). One section per task.

## T028: Auto-Route (US1), 2026-12-06

Environment: macOS, Java 21.0.9, jArchi (GraalJS; version not exposed), pyArchimate 2.4.1
(bridge protocol 1) from the project `.venv`.

| Step | Result |
|---|---|
| Run 1, any view | ❌ `TypeError: Cannot read property "x" from undefined`: `children()` returns the view's connections too; fixed in `pyaKindOf` (skip connections and objects without bounds) |
| Run 2, ecommerce copy, "Application Cooperation View" | ✅ `updated (0 nodes, 32 connections)` in 0.6 s; 20 "clearance relaxed" warnings (now grouped into one line per message) |
| No node moved, routes orthogonal (SC-002) | ✅ |
| One Undo reverts all connection changes (SC-007) | ✅ one Undo/Redo covers the whole run (also closes spike item d for bendpoints) |
| Wrong `PYTHON` path → message, no change | ✅ |
| `TIMEOUT_SECONDS = 0.001` → message, no change | ✅ |

## T033: Auto-Layout (US2), 2026-12-07

Environment: macOS, Archi with jArchi, pyArchimate 2.4.1 (bridge protocol 1) from the project `.venv`.

| Step (quickstart §6) | Result |
|---|---|
| 3. Layout (SC-004): no overlapping siblings, nested nodes stay in their parents, notes, groups and references kept | ✅ |
| 5. Timing (SC-005) on `perf-100-500.archimate` (views "Perf 100 nodes", 100 nodes / 150 connections, and "Perf 500 nodes", 500 / 750, generated like `tests/performance/test_bridge_performance.py`), Apple M2 Max, 32 GB, macOS 27.2.1 | Auto-Route: 100 nodes 3.1 s ✅ (target 10 s); 500 nodes 90 s ❌ over the 60 s target, under the 300 s default timeout (known, research R-13). Auto-Layout: 100 nodes 3 s ✅; 500 nodes 36 s ✅ (target 60 s). In line with the command-line runs (3.3 / 97 / 3.0 / 38 s) |

## T037: several views at once (US3), 2026-12-07

macOS. Selection of 3 views (one empty) and a folder: per-view summary lines as designed, and
one Undo reverts every view that changed (SC-007) ✅

## T041: failure cases (US4, SC-006), 2026-12-07

macOS. `GRID_SIZE = -1`, a bad `PYTHON` path, a tiny `TIMEOUT_SECONDS`, no selection, an
empty view, a read-only or locked model, and a connection drawn from a note or attached to
another connection: each left the model unchanged (no new Undo entry) and showed the error
message naming the cause ✅

## T053: fresh-install walk-through (SC-001), 2026-12-07

Followed `docs/guides/jarchi-getting-started.rst` with the manual install steps, on macOS, to
the end of Example 2: the page was clear, no fix needed.

Timing, 2026-12-07, with the stand-alone installer from the v2.5.0 release
(`pyArchimate-jArchi-installer-macos-universal2.zip`), macOS: **90 s** from download to
installed scripts ✅ (SC-001 target: under 10 minutes).

## T059: stand-alone installer from the release, 2026-12-07

macOS, `pyArchimate-jArchi-installer-macos-universal2.zip` downloaded from the v2.5.0 GitHub
release in a browser.

| Step | Result |
|---|---|
| First launch blocked by macOS (unsigned); *System Settings → Privacy & Security → Open Anyway* | ✅ as described on the getting-started page |
| Install into the Archi scripts folder (environment, scripts, `PYTHON` set) | ✅ 90 s from download (T053) |
| Refresh the Scripts Manager, run Example 1 (Auto-Route on "1 – Tidy my connections") | ✅ |

## Platforms, 2026-12-07

All manual runs were done on macOS. Windows and Linux were not tested: no machine available.
The Python side runs in CI on macOS, Linux and Windows; the jArchi scripts and the installer
are untested there in Archi.
