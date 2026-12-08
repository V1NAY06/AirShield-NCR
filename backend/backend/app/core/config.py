from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parents[1]
ENV_FILE = BASE_DIR / ".env"
HISTORICAL_CSV_PATH = (
    REPO_ROOT
    / "AirShield-NCR"
    / "frontend"
    / "js"
    / "backend"
    / "__pycache__"
    / "delhi_air_quality.csv"
)


def _load_env_file(path: Path) -> None:
    """Load key=value pairs from .env without overriding real environment variables."""
    if not path.is_file():
        return
    try:
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_env_file(ENV_FILE)


@dataclass(frozen=True)
class CitySpec:
    slug: str
    name: str
    state: str
    latitude: float
    longitude: float
    waqi_queries: tuple[str, ...]
    cpcb_city_aliases: tuple[str, ...]


NCR_CITIES: dict[str, CitySpec] = {
    "delhi": CitySpec(
        slug="delhi",
        name="Delhi",
        state="Delhi",
        latitude=28.6139,
        longitude=77.2090,
        waqi_queries=("delhi", "india/delhi/anand-vihar", "india/delhi/ito"),
        cpcb_city_aliases=("delhi", "new delhi"),
    ),
    "noida": CitySpec(
        slug="noida",
        name="Noida",
        state="Uttar Pradesh",
        latitude=28.5355,
        longitude=77.3910,
        waqi_queries=("noida", "india/noida/sector-62"),
        cpcb_city_aliases=("noida", "greater noida"),
    ),
    "gurugram": CitySpec(
        slug="gurugram",
        name="Gurugram",
        state="Haryana",
        latitude=28.4595,
        longitude=77.0266,
        waqi_queries=("gurugram", "gurgaon", "india/gurugram/vikas-sadan-gurgaon"),
        cpcb_city_aliases=("gurugram", "gurgaon"),
    ),
    "ghaziabad": CitySpec(
        slug="ghaziabad",
        name="Ghaziabad",
        state="Uttar Pradesh",
        latitude=28.6692,
        longitude=77.4538,
        waqi_queries=("ghaziabad", "india/ghaziabad/vasundhara"),
        cpcb_city_aliases=("ghaziabad",),
    ),
    "faridabad": CitySpec(
        slug="faridabad",
        name="Faridabad",
        state="Haryana",
        latitude=28.4089,
        longitude=77.3178,
        waqi_queries=("faridabad", "india/faridabad/sector-16a"),
        cpcb_city_aliases=("faridabad",),
    ),
}


def resolve_city(city: str | None) -> CitySpec:
    """Resolve a city name or slug to one of the five NCR cities."""
    if not city:
        return NCR_CITIES["delhi"]
    normalized = city.strip().lower().replace(" ", "")
    alias_map = {
        "delhi": "delhi",
        "delhincr": "delhi",
        "newdelhi": "delhi",
        "noida": "noida",
        "greaternoida": "noida",
        "gurugram": "gurugram",
        "gurgaon": "gurugram",
        "ghaziabad": "ghaziabad",
        "faridabad": "faridabad",
    }
    slug = alias_map.get(normalized)
    if slug is None:
        raise ValueError(
            f"Unsupported city '{city}'. Supported NCR cities: {', '.join(c.name for c in NCR_CITIES.values())}."
        )
    return NCR_CITIES[slug]


def get_env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def get_cache_ttl() -> int:
    raw = get_env("CACHE_TTL_SECONDS", "300")
    try:
        value = int(raw)
        return max(30, min(value, 3600))
    except ValueError:
        return 300


REQUEST_TIMEOUT = 12
USER_AGENT = "AirShield-NCR/2.0"
