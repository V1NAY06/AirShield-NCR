const API_BASE_URL = "http://127.0.0.1:8000";
const WEATHER_REFRESH_INTERVAL = 15 * 60 * 1000;

document.addEventListener("DOMContentLoaded", () => {
    loadWeather();
    loadAirQuality();
    window.setInterval(loadWeather, WEATHER_REFRESH_INTERVAL);
});

async function fetchApi(path) {
    const response = await fetch(`${API_BASE_URL}${path}`, {
        cache: "no-store",
    });

    if (!response.ok) {
        const errorBody = await response.json().catch(() => null);
        const detail = errorBody?.detail;
        throw new Error(
            typeof detail === "string" ? detail : `Request failed (${response.status})`,
        );
    }

    return response.json();
}

function setWeatherValue(name, value) {
    document.querySelectorAll(`[data-weather="${name}"]`).forEach((element) => {
        element.textContent = value;
    });
}

function setWeatherStatus(label, className) {
    document.querySelectorAll("[data-weather-status]").forEach((element) => {
        element.classList.remove("status-online", "status-warning");
        element.classList.add(className);
        element.textContent = label;
    });
}

async function loadWeather() {
    const updatedElement = document.getElementById("weatherUpdated");

    try {
        const weather = await fetchApi("/weather/");
        setWeatherValue("temperature", `${weather.temperature}°C`);
        setWeatherValue("humidity", `${weather.humidity}%`);
        setWeatherValue("wind", `${weather.wind_speed} km/h`);
        setWeatherValue("pressure", `${weather.pressure} hPa`);
        setWeatherValue("condition", weather.condition);
        setWeatherStatus("Live", "status-online");

        if (updatedElement) {
            updatedElement.textContent =
                `Latest observation: ${weather.observed_at.replace("T", " ")} IST`;
        }
    } catch (error) {
        console.error("Unable to load live weather:", error);
        setWeatherValue("temperature", "Unavailable");
        setWeatherValue("humidity", "Unavailable");
        setWeatherValue("wind", "Unavailable");
        setWeatherValue("pressure", "Unavailable");
        setWeatherValue("condition", "Unavailable");
        setWeatherStatus("Offline", "status-warning");

        if (updatedElement) {
            updatedElement.textContent =
                "Weather unavailable. Check that the backend is running, then refresh.";
        }
    }
}

async function loadAirQuality() {
    try {
        const airQuality = await fetchApi("/aqi/");
        const aqiElement = document.getElementById("currentAQI");
        const statusElement = document.getElementById("aqiStatus");

        if (aqiElement) {
            aqiElement.textContent = airQuality.aqi;
        }
        if (statusElement) {
            statusElement.textContent = airQuality.status;
        }

        document.querySelectorAll('[data-air-quality="pm25"]').forEach((element) => {
            const value = document.createElement("span");
            value.textContent = airQuality.pm25;
            const unit = document.createElement("small");
            unit.textContent = " µg/m³";
            element.replaceChildren(value, unit);
        });
    } catch (error) {
        console.error("Unable to load air quality:", error);
        const aqiElement = document.getElementById("currentAQI");
        const statusElement = document.getElementById("aqiStatus");

        if (aqiElement) {
            aqiElement.textContent = "Unavailable";
        }
        if (statusElement) {
            statusElement.textContent = "Air-quality service unavailable";
        }
        document.querySelectorAll('[data-air-quality="pm25"]').forEach((element) => {
            element.textContent = "Unavailable";
        });
    }
}
