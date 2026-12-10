import pytest

from lots_twin.pipeline.coverage import check_coverage

BIG = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (0.0, 0.0))
SMALL = ((2.0, 2.0), (4.0, 2.0), (4.0, 4.0), (2.0, 4.0), (2.0, 2.0))


def test_a_municipality_fully_inside_is_covered() -> None:
    c = check_coverage(SMALL, BIG)
    assert c.covered and (c.vertices_inside, c.vertices_total, c.edges_crossing) == (4, 4, 0)


def test_a_vertex_outside_is_not_covered() -> None:
    outside = ((2.0, 2.0), (12.0, 2.0), (12.0, 4.0), (2.0, 4.0), (2.0, 2.0))
    c = check_coverage(outside, BIG)
    assert not c.covered and c.vertices_inside == 2 and c.edges_crossing > 0


def test_a_concave_footprint_with_all_vertices_inside_still_fails_when_an_edge_crosses() -> None:
    # A U-shaped footprint: the municipality's vertices sit in the two arms, but its top edge crosses the notch.
    u_shape = (
        (0.0, 0.0),
        (10.0, 0.0),
        (10.0, 10.0),
        (7.0, 10.0),
        (7.0, 3.0),
        (3.0, 3.0),
        (3.0, 10.0),
        (0.0, 10.0),
        (0.0, 0.0),
    )
    arms = ((1.0, 1.0), (9.0, 1.0), (9.0, 9.0), (1.0, 9.0), (1.0, 1.0))
    c = check_coverage(arms, u_shape)
    assert c.vertices_inside == 4 and c.edges_crossing > 0 and not c.covered


def test_a_touching_boundary_is_not_counted_as_a_crossing() -> None:
    touching = ((0.0, 0.0), (10.0, 0.0), (10.0, 5.0), (0.0, 5.0), (0.0, 0.0))
    assert check_coverage(touching, BIG).edges_crossing == 0


def test_a_vertex_on_the_footprint_boundary_counts_as_inside() -> None:
    on_edge = ((0.0, 5.0), (3.0, 5.0), (3.0, 6.0), (0.0, 6.0), (0.0, 5.0))
    assert check_coverage(on_edge, BIG).vertices_inside == 4


def test_a_disjoint_municipality_is_not_covered() -> None:
    far = ((20.0, 20.0), (21.0, 20.0), (21.0, 21.0), (20.0, 21.0), (20.0, 20.0))
    c = check_coverage(far, BIG)
    assert c.vertices_inside == 0 and not c.covered


@pytest.mark.parametrize("ring", [((0.0, 0.0), (1.0, 0.0), (0.0, 0.0)), ()])
def test_rings_that_are_too_short_are_refused(ring: tuple) -> None:
    with pytest.raises(ValueError):
        check_coverage(ring, BIG)


def test_vertices_exactly_on_the_right_edge_of_the_footprint_count_as_inside() -> None:
    # (10, 4) and (10, 6) sit on BIG's right edge x = 10: plain ray casting would call them outside.
    on_right = ((10.0, 4.0), (10.0, 6.0), (9.0, 6.0), (9.0, 4.0), (10.0, 4.0))
    c = check_coverage(on_right, BIG)
    assert c.vertices_inside == 4 and c.covered
