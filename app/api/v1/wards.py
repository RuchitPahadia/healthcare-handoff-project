"""Ward endpoints, for admins."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.unit_of_work import unit_of_work
from app.dependencies import CurrentUser, require_role
from app.models.ward import Ward
from app.schemas.ward import WardCreate, WardList, WardResponse
from app.services.ward_service import create_ward

router = APIRouter(prefix="/wards", tags=["wards"])


@router.get("", response_model=WardList)
def list_wards(
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_role("admin")),
):
    """Every ward, by name."""
    return WardList(items=[WardResponse(id=w.id, name=w.name)
                           for w in db.query(Ward).order_by(Ward.name_key)])


@router.post("", response_model=WardResponse, status_code=status.HTTP_201_CREATED)
def add_ward(
    request: WardCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_role("admin")),
):
    with unit_of_work(db):
        ward = create_ward(db, request.name, current_user.user_id)
        response = WardResponse(id=ward.id, name=ward.name)
    return response
