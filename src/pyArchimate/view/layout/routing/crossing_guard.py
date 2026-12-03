"""Single acceptance guard for crossing-reduction changes (feature 019, R-5).

Every candidate change to a route is checked against a snapshot taken when crossing reduction
starts: orthogonality, node clearance, parallel gap, post-turn length, length/bend budget and
a strict decrease in net crossings.
"""
