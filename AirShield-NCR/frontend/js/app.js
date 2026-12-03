const API = "http://127.0.0.1:8000";

document.addEventListener("DOMContentLoaded", () => {
    loadWeather();
    loadPM25();
    testBackend();
});


// =========================
// BACKEND TEST
// =========================

async function testBackend() {
    try {
        const response = await fetch(`${API}/aqi/`);

        if (!response.ok) {
            throw new Error(`HTTP Error: ${response.status}`);
        }

        const data = await response.json();

        console.log("✅ Backend Connected!");
        console.log("AQI Data:", data);

        // AQI display
        document.querySelectorAll('[data-air-quality="aqi"]').forEach((el) => {
            el.textContent = data.aqi;
        });

    } catch (error) {
        console.error("❌ Backend Connection Failed:", error);
    }
}


// =========================
// WEATHER
// =========================

async function loadWeather() {
    try {
        const response = await fetch(`${API}/weather/`);

        if (!response.ok) {
            throw new Error(`Weather API error: ${response.status}`);
        }

        const data = await response.json();

        console.log("🌤️ WEATHER:", data);

        // Temperature
        document
            .querySelectorAll('[data-weather="temperature"]')
            .forEach((el) => {
                el.textContent = `${data.temperature}°C`;
            });

        // Humidity
        document
            .querySelectorAll('[data-weather="humidity"]')
            .forEach((el) => {
                el.textContent = `${data.humidity}%`;
            });

        // Wind
        document
            .querySelectorAll('[data-weather="wind"]')
            .forEach((el) => {
                el.textContent = `${data.wind_speed} km/h`;
            });

        // Condition
        document
            .querySelectorAll('[data-weather="condition"]')
            .forEach((el) => {
                el.textContent = data.condition;
            });

    } catch (error) {
        console.error("❌ WEATHER ERROR:", error);
    }
}


// =========================
// PM2.5 / AQI
// =========================

async function loadPM25() {
    try {
        const response = await fetch(`${API}/aqi/`);

        if (!response.ok) {
            throw new Error(`AQI API error: ${response.status}`);
        }

        const data = await response.json();

        console.log("🌫️ AQI:", data);

        // PM2.5
        document
            .querySelectorAll('[data-air-quality="pm25"]')
            .forEach((el) => {
                el.innerHTML = `${data.pm25} <small>µg/m³</small>`;
            });

        // PM10
        document
            .querySelectorAll('[data-air-quality="pm10"]')
            .forEach((el) => {
                el.innerHTML = `${data.pm10} <small>µg/m³</small>`;
            });

        // AQI
        document
            .querySelectorAll('[data-air-quality="aqi"]')
            .forEach((el) => {
                el.textContent = data.aqi;
            });

        // Status
        document
            .querySelectorAll('[data-air-quality="status"]')
            .forEach((el) => {
                el.textContent = data.status;
            });

    } catch (error) {
        console.error("❌ PM2.5 ERROR:", error);
    }
}