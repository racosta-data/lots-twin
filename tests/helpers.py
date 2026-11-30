from lots_twin.domain.models import Context
from lots_twin.pipeline.cases import clean_facts


def ctx(**overrides: object) -> Context:
    """A clean scene with some facts changed. None means the fact is absent."""
    return Context(**{**clean_facts(), **overrides})  # type: ignore[arg-type]
