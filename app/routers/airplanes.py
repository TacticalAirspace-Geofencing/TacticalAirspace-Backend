from fastapi import APIRouter, HTTPException
from app.schemas import AircraftListResponse
from app.services.opensky_service import fetch_live_airplanes

router = APIRouter(
    prefix="/airplanes",
    tags=["Airplanes"]
)

@router.get("/live", response_model=AircraftListResponse)
async def get_live_airplanes_route():
    """ Türkiye hava sahasındaki canlı uçak verilerini döndürür.
    5 saniyelik önbellek (Cache) korumasına sahiptir.
    """
    try:
        data = await fetch_live_airplanes()
        if isinstance(data,list):
            return { #veri liste olarak gelirse şemaya göre çevirir
                "total": len(data),
                "airplanes": data
            }
        return data
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Uçak verileri çekilirken bir hata oluştu: {str(e)}"

        )