from dataclasses import dataclass, field
from typing import Any

from .enums import DQCode, State, Subreason
from .errors import ContractError


@dataclass(frozen=True)
class Result:
    """Outcome of one cell. The combinations that are allowed follow the contract (sections 3.1 and 3.2)."""

    state: State
    subreason: Subreason | None
    measured: str
    code: DQCode | None

    def __post_init__(self) -> None:
        if self.state is State.PASS and (self.subreason is not None or self.code is not None):
            raise ContractError("PASS carries neither a subreason nor a code")
        if self.state is State.FAIL and (self.subreason is not None or self.code is None):
            raise ContractError("FAIL needs a code and no subreason")
        if self.state is State.UNKNOWN:
            self._check_unknown()

    def _check_unknown(self) -> None:
        if self.subreason is None:
            raise ContractError("UNKNOWN needs a subreason")
        not_evaluated = self.subreason is Subreason.NOT_EVALUATED
        if not_evaluated and self.code is not None:
            raise ContractError("NOT_EVALUATED carries no code")
        if not not_evaluated and self.code is None:
            raise ContractError(f"UNKNOWN / {self.subreason.value} needs a code")


@dataclass(frozen=True)
class CellOutcome:
    cell: str
    result: Result
    rule_version: str
    threshold: dict[str, Any] = field(default_factory=dict)


def _check_percentage(name: str, value: float | None) -> None:
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int | float) or not 0 <= value <= 100:
        raise ContractError(f"{name}={value!r} is not a percentage between 0 and 100: an impossible measurement")


@dataclass
class Context:
    """Facts already measured about one scene. None means the fact is absent (never assumed)."""

    scene_in_registry: bool | None = None
    hash_published: str | None = None
    hash_received: str | None = None
    file_opens: bool | None = None
    baseline: str | None = None
    crs_metadata: int | None = None
    crs_file: int | None = None
    footprint_valid: bool | None = None
    bbox_matches_raster: bool | None = None
    covered_pct: float | None = None
    bands: list[str] | None = None
    metadata_offset: int | None = None
    max_dn: int | None = None
    usable_coverage_pct: float | None = None

    def __post_init__(self) -> None:
        _check_percentage("covered_pct", self.covered_pct)
        _check_percentage("usable_coverage_pct", self.usable_coverage_pct)
        if self.bands is not None and not all(isinstance(b, str) for b in self.bands):
            raise ContractError("bands must be a list of band names")


@dataclass
class VectorFacts:
    """Facts about the territory layer. A fact that was not provided is None, never assumed OK."""

    geometry_valid: bool | None = None
    attributes_complete: bool | None = None
    code_in_catalog: bool | None = None
    version_effective: bool | None = None


@dataclass(frozen=True)
class VectorOutcome:
    open: bool
    code: DQCode | None
    failed_check: str | None
