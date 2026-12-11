from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User, AlertSession
from app.schemas import AlertSessionResponse

router = APIRouter(prefix="/alerts", tags=["Alerts"])

@router.get("/", response_model=List[AlertSessionResponse])
#yanit alertsessionresponse formatında döner
def get_alerts(
        status: Optional[str] = Query(None, description="Type ACTIVE or PASSIVE to filter"),
        #status bossa passive active tüm alertleri getirir
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user) #sadece giriş yapmış kullanıcılar erişir
):
    query = db.query(AlertSession)
    if status:
        query = query.filter(AlertSession.status == status.upper())

    return query.order_by(AlertSession.started_at.desc()).all()
    # alarmları en yeniden en eskiye sıralayarak döndürür