"""Edge-fan ordering and post-routing untangling (feature 019, R-2/R-3).

Connections that leave or reach the same node edge form a fan. Their anchor positions and
first-turn coordinates are permuted so that the bundle nests and no two members cross near
the node; the following parallel corridor segments are reordered to match.
"""
