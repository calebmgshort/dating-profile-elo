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
    # Share of photos whose owners keep them active, with karma_per_active
    # karma each: the karma tier. 0 means everything is in the free tier.
    karma_share: float = 0.0
    karma_per_active: int = 0
    # Share of photos present from the start; the rest join one by one,
    # evenly spread over the run, like newly submitted profiles.
    initial_share: float = 1.0

    def karma_photo_indexes(self) -> set[int]:
        """Every k-th photo, so the karma tier mixes early and late arrivals."""
        if self.karma_share <= 0:
            return set()
        stride = round(1 / self.karma_share)
        return set(range(0, self.n_photos, stride))

    def arrival_votes(self) -> list[int]:
        """For each photo, how many votes have been cast when it joins."""
        n_initial = max(2, round(self.n_photos * self.initial_share))
        n_late = self.n_photos - n_initial
        return [0] * n_initial + [round(self.n_votes * (i + 1) / (n_late + 1)) for i in range(n_late)]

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
        Scenario(
            "karma_minority",
            "100 voters; only 1 in 5 profiles is active, with 40 karma each",
            n_voters=100, activity=_equal(100), karma_share=0.2, karma_per_active=40,
        ),
        Scenario(
            "arrivals",
            "100 voters; half the profiles are there from the start, the rest join over the run",
            n_voters=100, activity=_equal(100), initial_share=0.5,
        ),
    )
}
