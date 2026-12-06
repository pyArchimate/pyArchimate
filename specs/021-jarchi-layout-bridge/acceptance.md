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
