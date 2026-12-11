from fastapi import FastAPI
from app.routers import auth, geofences, airplanes, alerts
from app import models
from app.database import engine, SessionLocal
from app.seed import seed_geofences

models.base.metadata.create_all(bind=engine)
db = SessionLocal()
try:
    seed_geofences(db)
finally:
    db.close()

app = FastAPI(title="Tactical Airspace Radar and Geofencing System Simulation")
app.include_router(auth.router)
app.include_router(airplanes.router)
app.include_router(geofences.router)
app.include_router(alerts.router)
@app.get("/", tags=["root"])
def root():
    return {"message": "Tactical Airspace Radar System is running."}
