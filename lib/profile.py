"""Load career_profile.yaml — the grounded proof bank. It is the ceiling."""
from dataclasses import dataclass, field
import yaml


@dataclass
class Bullet:
    claim: str
    metric: str = ""
    methods: list = field(default_factory=list)
    keywords: list = field(default_factory=list)


@dataclass
class Artifact:
    name: str
    one_line: str
    outcome: str = ""
    url: str = ""
    keywords: list = field(default_factory=list)


@dataclass
class Profile:
    summaries: dict            # track -> str
    _bullets: dict             # track -> list[Bullet]
    _artifacts: dict           # track -> list[Artifact]
    ceilings: list
    name: str = ""

    def summary(self, track):
        return self.summaries.get(track, "")

    def bullets(self, track):
        return self._bullets.get(track, [])

    def artifacts(self, track):
        return self._artifacts.get(track, [])


def load_profile(path):
    with open(path) as f:
        raw = yaml.safe_load(f) or {}
    tracks = raw.get("tracks", {})
    bullets, artifacts = {}, {}
    for track, block in tracks.items():
        bullets[track] = [Bullet(**b) for b in (block.get("bullets") or [])]
        artifacts[track] = [Artifact(**a) for a in (block.get("artifacts") or [])]
    return Profile(
        summaries=raw.get("professional_summaries", {}),
        _bullets=bullets,
        _artifacts=artifacts,
        ceilings=raw.get("ceilings", []),
        name=raw.get("name", ""),
    )
