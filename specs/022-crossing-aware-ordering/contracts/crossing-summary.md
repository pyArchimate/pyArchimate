# Contract: route-shape metrics in CrossingSummary

```python
from pyArchimate.view.layout import crossing_summary, validate_routing

s = crossing_summary(view)            # or a .archimate / .xml / .svg path
s.bends, s.length, s.overlaps         # new, informational
validate_routing(path).crossings.bends
print(s.format())
# crossings: total=… straight-line=… excess=… | double pairs=… (avoidable …) | near-edge=… (avoidable …) | bends=… length=… overlaps=…
```

- `bends`: per connection, count of direction changes of the resolved points (anchors included); summed.
- `length`: per connection, Manhattan length of the resolved points; summed; float px.
- `overlaps`: pairs `(segment of conn A, segment of conn B)`, A ≠ B, same view, both horizontal (or both vertical) on the same line within 0.5 px, sharing a positive length.
- Positional construction `CrossingSummary(total, straight, excess, dp, dpa, ne, nea, records)` still valid (new fields default to 0).
- Reference view for tests: conn 1 = `(0,0)→(100,0)→(100,100)→(200,100)` (2 bends, 300 px); conn 2 = `(40,0)→(80,0)` shares 40 px with conn 1 → `bends=2`, `length=340`, `overlaps=1`.
