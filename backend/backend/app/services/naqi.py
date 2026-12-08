from __future__ import annotations

from typing import Any

# Official India CPCB National Air Quality Index (NAQI) breakpoints
# Format: (c_low, c_high, i_low, i_high)
CPCB_BREAKPOINTS: dict[str, list[tuple[float, float, int, int]]] = {
    "pm25": [
        (0.0, 30.0, 0, 50),
        (30.0, 60.0, 51, 100),
        (60.0, 90.0, 101, 200),
        (90.0, 120.0, 201, 300),
        (120.0, 250.0, 301, 400),
        (250.0, 500.0, 401, 500),
    ],
    "pm10": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 250.0, 101, 200),
        (250.0, 350.0, 201, 300),
        (350.0, 430.0, 301, 400),
        (430.0, 600.0, 401, 500),
    ],
    "no2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 180.0, 101, 200),
        (180.0, 280.0, 201, 300),
        (280.0, 400.0, 301, 400),
        (400.0, 800.0, 401, 500),
    ],
    "so2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 380.0, 101, 200),
        (380.0, 800.0, 201, 300),
        (800.0, 1600.0, 301, 400),
        (1600.0, 2400.0, 401, 500),
    ],
    "co_mg": [
        (0.0, 1.0, 0, 50),
        (1.0, 2.0, 51, 100),
        (2.0, 10.0, 101, 200),
        (10.0, 17.0, 201, 300),
        (17.0, 34.0, 301, 400),
        (34.0, 50.0, 401, 500),
    ],
    "o3": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 168.0, 101, 200),
        (168.0, 208.0, 201, 300),
        (208.0, 748.0, 301, 400),
        (748.0, 1000.0, 401, 500),
    ],
}


def compute_sub_index(pollutant: str, concentration: float | None) -> int | None:
    """Compute CPCB NAQI sub-index for one pollutant concentration."""
    if concentration is None or concentration < 0:
        return None
    table = CPCB_BREAKPOINTS.get(pollutant)
    if not table:
        return None

    for c_low, c_high, i_low, i_high in table:
        if concentration <= c_high:
            if c_high == c_low:
                return i_high
            sub = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
            return int(round(sub))

    # Above upper table bound
    return 500


def get_cpcb_category(aqi: int | float | None) -> str | None:
    if aqi is None:
        return None
    value = float(aqi)
    if value <= 50:
        return "Good"
    if value <= 100:
        return "Satisfactory"
    if value <= 200:
        return "Moderate"
    if value <= 300:
        return "Poor"
    if value <= 400:
        return "Very Poor"
    return "Severe"


def get_grap_stage(aqi: int | float | None) -> dict[str, Any]:
    """Map an observed AQI value to Delhi NCR CPCB GRAP stage thresholds."""
    if aqi is None:
        return {
            "stage": None,
            "label": "Data unavailable",
            "severity": "unavailable",
            "action_summary": "AQI measurement required to evaluate GRAP threshold.",
        }
    val = int(round(float(aqi)))
    if val > 450:
        return {
            "stage": "Stage IV",
            "label": "Severe+ (AQI > 450)",
            "severity": "critical",
            "action_summary": "AQI exceeds 450 threshold (GRAP Stage IV Severe+).",
        }
    if val >= 401:
        return {
            "stage": "Stage III",
            "label": "Severe (AQI 401-450)",
            "severity": "critical",
            "action_summary": "AQI in 401-450 Severe band (GRAP Stage III).",
        }
    if val >= 301:
        return {
            "stage": "Stage II",
            "label": "Very Poor (AQI 301-400)",
            "severity": "warning",
            "action_summary": "AQI in 301-400 Very Poor band (GRAP Stage II).",
        }
    if val >= 201:
        return {
            "stage": "Stage I",
            "label": "Poor (AQI 201-300)",
            "severity": "warning",
            "action_summary": "AQI in 201-300 Poor band (GRAP Stage I).",
        }
    return {
        "stage": "Below GRAP",
        "label": f"{get_cpcb_category(val)} (AQI <= 200)",
        "severity": "online",
        "action_summary": "AQI at or below 200; GRAP restrictions not triggered by current reading.",
    }


def compute_cpcb_naqi(
    *,
    pm25: float | None = None,
    pm10: float | None = None,
    no2: float | None = None,
    so2: float | None = None,
    co_mg: float | None = None,
    o3: float | None = None,
) -> dict[str, Any]:
    """
    Compute CPCB NAQI from observed concentrations (never fabricating missing inputs).
    Note: CPCB standard uses max of available sub-indices when >=3 pollutants with PM2.5/PM10 are present;
    if fewer than 3 are available, we still report the computed max sub-index with explicit `sub_indices_used`.
    """
    inputs = {
        "pm25": pm25,
        "pm10": pm10,
        "no2": no2,
        "so2": so2,
        "co_mg": co_mg,
        "o3": o3,
    }
    sub_indices: dict[str, int] = {}
    for name, val in inputs.items():
        sub = compute_sub_index(name, val)
        if sub is not None:
            sub_indices[name] = sub

    if not sub_indices:
        return {
            "aqi": None,
            "category": None,
            "prominent_pollutant": None,
            "sub_indices": {},
            "official_3_pollutant_rule_met": False,
        }

    prominent = max(sub_indices, key=lambda k: sub_indices[k])
    aqi_val = sub_indices[prominent]
    has_pm = ("pm25" in sub_indices) or ("pm10" in sub_indices)

    return {
        "aqi": aqi_val,
        "category": get_cpcb_category(aqi_val),
        "prominent_pollutant": prominent.replace("_mg", "").upper(),
        "sub_indices": sub_indices,
        "official_3_pollutant_rule_met": has_pm and len(sub_indices) >= 3,
    }
