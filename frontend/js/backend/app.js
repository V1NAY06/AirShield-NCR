const API = "http://127.0.0.1:8000";

document.addEventListener("DOMContentLoaded", function () {

    loadWeather();
    loadPM25();

});


/* =========================
   WEATHER
========================= */

async function loadWeather() {

    try {

        const response = await fetch(
            API + "/api/weather"
        );

        const data = await response.json();

        console.log("WEATHER:", data);

        document
            .querySelectorAll('[data-weather="temperature"]')
            .forEach(function (el) {
                el.textContent =
                    data.temperature_c + "°C";
            });

        document
            .querySelectorAll('[data-weather="humidity"]')
            .forEach(function (el) {
                el.textContent =
                    data.humidity_percent + "%";
            });

        document
            .querySelectorAll('[data-weather="wind"]')
            .forEach(function (el) {
                el.textContent =
                    data.wind_speed_kmh + " km/h";
            });

        document
            .querySelectorAll('[data-weather="pressure"]')
            .forEach(function (el) {
                el.textContent =
                    data.pressure_hpa + " hPa";
            });

    }

    catch (error) {

        console.error(
            "WEATHER ERROR:",
            error
        );

    }

}


/* =========================
   PM2.5
========================= */

async function loadPM25() {

    try {

        const response = await fetch(
            API + "/api/air-quality-live"
        );

        const data = await response.json();

        console.log("PM2.5:", data);

        document
            .querySelectorAll(
                '[data-air-quality="pm25"]'
            )
            .forEach(function (el) {

                el.innerHTML =
                    data.pm25 +
                    ' <small>µg/m³</small>';

            });

    }

    catch (error) {

        console.error(
            "PM2.5 ERROR:",
            error
        );

    }

}