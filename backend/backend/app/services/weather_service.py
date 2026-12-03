import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class WeatherServiceError(Exception):
    pass


WEATHER_CONDITIONS = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}


def get_current_weather():
    parameters = urlencode(
        {
            "latitude": 28.6139,
            "longitude": 77.2090,
            "current": (
                "temperature_2m,relative_humidity_2m,weather_code,"
                "pressure_msl,wind_speed_10m"
            ),
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "timezone": "Asia/Kolkata",
            "forecast_days": 1,
        }
    )
    request = Request(
        f"https://api.open-meteo.com/v1/forecast?{parameters}",
        headers={"Accept": "application/json", "User-Agent": "AirShield-NCR/1.0"},
    )

    try:
        with urlopen(request, timeout=10) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise WeatherServiceError("Could not retrieve current Delhi weather.") from exc

    current = payload.get("current") if isinstance(payload, dict) else None
    if not isinstance(current, dict):
        raise WeatherServiceError("Weather provider returned no current observations.")

    required_fields = (
        "temperature_2m",
        "relative_humidity_2m",
        "weather_code",
        "pressure_msl",
        "wind_speed_10m",
        "time",
    )
    if any(field not in current for field in required_fields):
        raise WeatherServiceError("Weather provider returned incomplete observations.")

    try:
        weather_code = int(current["weather_code"])
        temperature = float(current["temperature_2m"])
        humidity = float(current["relative_humidity_2m"])
        pressure = float(current["pressure_msl"])
        wind_speed = float(current["wind_speed_10m"])
        observed_at = str(current["time"])
    except (TypeError, ValueError) as exc:
        raise WeatherServiceError("Weather provider returned invalid observations.") from exc

    return {
        "city": "Delhi NCR",
        "temperature": temperature,
        "humidity": humidity,
        "wind_speed": wind_speed,
        "pressure": pressure,
        "condition": WEATHER_CONDITIONS.get(weather_code, "Unknown conditions"),
        "observed_at": observed_at,
        "source": "Open-Meteo",
    }