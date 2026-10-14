"""The scenarios the simulator runs, as data."""
from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    n_voters: int
    # Relative activity of each voter; must have n_voters entries.
    activity: tuple[float, ...]
    # Spread (standard deviation) of each voter's personal taste offset, in
    # rating points. 0 means everyone agrees exactly.
    taste_spread: float = 150.0
    n_photos: int = 50
    # Spread of the photos' true scores around 1500.
    photo_spread: float = 200.0
    n_votes: int = 2000
    checkpoints: tuple[int, ...] = field(default=(100, 250, 500, 1000, 2000))

    def with_taste_spread(self, taste_spread: float) -> "Scenario":
        return replace(self, name=f"{self.name}@tau={taste_spread:g}", taste_spread=taste_spread)


def _equal(n: int) -> tuple[float, ...]:
    return (1.0,) * n


def _one_heavy(n: int, heavy_share: float) -> tuple[float, ...]:
    return (heavy_share,) + ((1 - heavy_share) / (n - 1),) * (n - 1)


def _power_law(n: int) -> tuple[float, ...]:
    # Zipf-like: the 2nd voter is half as active as the 1st, the 3rd a third, ...
    return tuple(1 / (i + 1) for i in range(n))


SCENARIOS = {
    scenario.name: scenario
    for scenario in (
        Scenario(
            "control",
            "Everyone has identical taste - Glicko should be well calibrated; if not, the simulator is wrong",
            n_voters=100, activity=_equal(100), taste_spread=0.0,
        ),
        Scenario(
            "crowd",
            "100 voters with roughly equal activity",
            n_voters=100, activity=_equal(100),
        ),
        Scenario(
            "heavy_voter",
            "One voter casts 80% of the votes",
            n_voters=20, activity=_one_heavy(20, 0.8),
        ),
        Scenario(
            "small_community",
            "Only 5 voters",
            n_voters=5, activity=_equal(5),
        ),
        Scenario(
            "realistic_skew",
            "100 voters with power-law activity (a few vote a lot, most vote a little)",
            n_voters=100, activity=_power_law(100),
        ),
    )
}
