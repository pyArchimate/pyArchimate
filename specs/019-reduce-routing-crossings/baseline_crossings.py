import sys, time, contextlib, io
sys.path.insert(0, ".")
sys.path.insert(0, "examples")
from itertools import combinations
from src.pyArchimate.view.layout import RoutingConfig, auto_route, auto_layout, LayoutConfig, validate_routing
from src.pyArchimate.view.layout.routing.segment_separation import _crossing_points
from tests.integration.routing_corpus import random_view, ecommerce_view, ecommerce_view_count

def metrics(view, config):
    rep = validate_routing(view, anchor_model="projection", config=config)
    conns = [c for c in rep.connections if len(c.points) >= 2]
    tot = dbl = fan = 0
    for a, b in combinations(conns, 2):
        pts = _crossing_points(list(a.points), list(b.points))
        tot += len(pts); dbl += len(pts) >= 2
        shared = {a.source, a.target} & {b.source, b.target}
        if not shared or not pts: continue
        # near-edge: crossing on first/last 2 segments of both routes at the shared-node end
        def near(c, node):
            P = list(c.points)
            segs = P[:3] if c.source == node else P[-3:]
            xs=[p.x for p in segs]; ys=[p.y for p in segs]
            return min(xs),max(xs),min(ys),max(ys)
        for n in shared:
            ba, bb = near(a, n), near(b, n)
            for x, y in pts:
                if all(bx0-0.5<=x<=bx1+0.5 and by0-0.5<=y<=by1+0.5 for bx0,bx1,by0,by1 in (ba,bb)):
                    fan += 1
    return len(conns), tot, dbl, fan

cases = [("random", i) for i in range(50)] + [("ecommerce", i) for i in range(ecommerce_view_count())]
T = {"route":[0,0,0,0], "layout+route":[0,0,0,0]}
rows=[]
for kind, i in cases:
    for pipe in T:
        _, view = random_view(i) if kind=="random" else ecommerce_view(i)
        cfg = RoutingConfig(allow_node_move=False)
        with contextlib.redirect_stdout(io.StringIO()):
            if pipe=="layout+route": auto_layout(view, LayoutConfig())
            auto_route(view, cfg)
        m = metrics(view, cfg)
        for k in range(4): T[pipe][k]+=m[k]
        if kind=="ecommerce": rows.append((f"{kind}-{i}",pipe,*m))
for r in rows: print(r)
print("TOTALS (conns, crossings, double-pairs, near-edge-fan):", T)
# tutorial
import tutorial_auto_layout_routing as t
with contextlib.redirect_stdout(io.StringIO()):
    model, view = t.build_messy_model()[:2]
    t.run_auto_layout(view); t.run_auto_route(view)
print("tutorial", metrics(view, t.routing_config()))
