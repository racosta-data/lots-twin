"""Does a scene's footprint cover the whole municipality? (rule B3, decided by geometry, no pixels.)

Two checks, both needed. Every vertex of the municipality must lie inside the footprint, and no edge of the
municipality may cross an edge of the footprint. The second check catches what the first misses: a
concave footprint can have all vertices of the municipality inside and still cut across it between two vertices.

Limits, stated on purpose: a boundary that only touches (collinear or through a vertex) is not counted as a crossing,
so a touching case passes. Coordinates are plain lon/lat; both rings must already be closed and in CRS84.
"""

from dataclasses import dataclass

Point = tuple[float, float]
Ring = tuple[Point, ...]


@dataclass(frozen=True)
class Coverage:
    vertices_inside: int
    vertices_total: int
    edges_crossing: int

    @property
    def covered(self) -> bool:
        return self.vertices_inside == self.vertices_total and self.edges_crossing == 0


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_cross(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    """True only when the two segments cross in their interiors (strict sign changes on both)."""
    d1, d2 = _orientation(q1, q2, p1), _orientation(q1, q2, p2)
    d3, d4 = _orientation(p1, p2, q1), _orientation(p1, p2, q2)
    return d1 * d2 < 0 and d3 * d4 < 0


def _inside(point: Point, ring: Ring) -> bool:
    """Ray casting. Points exactly on the boundary are treated as inside."""
    x, y = point
    inside = False
    for i in range(len(ring) - 1):
        (x1, y1), (x2, y2) = ring[i], ring[i + 1]
        if (
            _orientation((x1, y1), (x2, y2), point) == 0
            and min(x1, x2) <= x <= max(x1, x2)
            and min(y1, y2) <= y <= max(y1, y2)
        ):
            return True
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def check_coverage(municipality: Ring, footprint: Ring) -> Coverage:
    """Compare a municipality ring with a footprint ring. Both rings are closed (first point = last point)."""
    if len(municipality) < 4 or len(footprint) < 4:
        raise ValueError("both rings need at least four positions")
    inside = sum(_inside(p, footprint) for p in municipality[:-1])
    crossings = 0
    for i in range(len(municipality) - 1):
        for j in range(len(footprint) - 1):
            if _segments_cross(municipality[i], municipality[i + 1], footprint[j], footprint[j + 1]):
                crossings += 1
    return Coverage(vertices_inside=inside, vertices_total=len(municipality) - 1, edges_crossing=crossings)
