from fastapi import APIRouter
from app.schemas import AQIInput
import pickle
from pathlib import Path

router = APIRouter(prefix="/forecast", tags=["Forecast"])

# Load model
MODEL_PATH = Path(__file__).resolve().parents[2] / "ml" / "model.pkl"

with open(MODEL_PATH, "rb") as file:
    model = pickle.load(file)


def predict_aqi(pm25, pm10, temperature, humidity):
    """
    Simple nearest-data-point prediction.
    """
    input_data = [pm25, pm10, temperature, humidity]

    best_aqi = None
    best_distance = float("inf")

    for features, aqi in model["data"]:
        distance = sum(
            (input_data[i] - features[i]) ** 2
            for i in range(4)
        )

        if distance < best_distance:
            best_distance = distance
            best_aqi = aqi

    return best_aqi


def get_status(aqi):
    if aqi <= 50:
        return "Good"
    elif aqi <= 100:
        return "Satisfactory"
    elif aqi <= 200:
        return "Unhealthy"
    elif aqi <= 300:
        return "Very Unhealthy"
    else:
        return "Hazardous"


@router.post("/predict")
def predict_forecast(data: AQIInput):

    predicted_aqi = predict_aqi(
        data.pm25,
        data.pm10,
        data.temperature,
        data.humidity
    )

    return {
        "city": "Delhi NCR",
        "pm25": data.pm25,
        "pm10": data.pm10,
        "temperature": data.temperature,
        "humidity": data.humidity,
        "predicted_aqi": predicted_aqi,
        "status": get_status(predicted_aqi)
    }