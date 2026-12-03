import pickle
import os

# Simple AQI training data
data = [
    ([20, 40, 25, 50], 50),
    ([40, 70, 28, 55], 80),
    ([60, 100, 30, 60], 110),
    ([80, 130, 32, 65], 140),
    ([100, 160, 35, 70], 170),
    ([120, 190, 36, 75], 200),
    ([150, 220, 38, 80], 250),
    ([180, 250, 40, 85], 300)
]

# Store model data
model = {
    "type": "simple_aqi_model",
    "data": data,
    "features": ["pm25", "pm10", "temperature", "humidity"]
}

# Save model
os.makedirs("backend/ml", exist_ok=True)

with open("backend/ml/model.pkl", "wb") as file:
    pickle.dump(model, file)

print("AQI model created successfully!")
print("Saved: backend/ml/model.pkl")