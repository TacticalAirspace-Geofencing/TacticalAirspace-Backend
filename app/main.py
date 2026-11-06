from fastapi import FastAPI
from app.routers import auth

app = FastAPI(title="Tactical Airspace Radar and Geofencing System Simulation")
app.include_router(auth.router)
@app.get("/", tags=["root"])
def root():
    return {"message": "Tactical Airspace Radar System is running."}
