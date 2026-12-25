"""Patient endpoints."""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session
import uuid

from app import policy
from app.api.v1.search import MAX_SEARCH, patient_matches
from app.api.v1.serializers import patient_response, patient_responses
from app.db.database import get_db
from app.db.unit_of_work import on_duplicate, unit_of_work
from app.db.versioning import lock_row
from app.dependencies import (
    CurrentUser, caller_now, get_current_user, require_creator, require_role,
)
from app.schemas.common import MAX_OFFSET
from app.schemas.patient import PatientCreate, PatientList, PatientPatch, PatientResponse
from app.models.patient import Patient
from app.repositories.patient_repo import PatientRepository
from app.exceptions import ResourceNotFound, MRNAlreadyExists
from app.services.audit_service import AuditService
from app.services.ward_service import require_ward_exists

router = APIRouter(prefix="/patients", tags=["patients"])


@router.post("", response_model=PatientResponse, status_code=status.HTTP_201_CREATED)
def create_patient(
    request: PatientCreate,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_creator),
):
    """Create a new patient, in the ward of whoever creates it."""
    
    repo = PatientRepository(db)
    audit = AuditService(db)
    
    with unit_of_work(db):
        existing = repo.find_by_mrn(request.mrn)
        if existing:
            raise MRNAlreadyExists(request.mrn)
    
        patient = Patient(
            id=str(uuid.uuid4()),
            mrn=request.mrn,
            name=request.name,
            date_of_birth=request.date_of_birth,
            created_by=current_user.user_id,
            ward_id=current_user.ward_id,
        )
    
        with on_duplicate("mrn", MRNAlreadyExists(request.mrn)):
            patient = repo.create(patient)
        # Our write holds the lock now, and an admin may have moved the creator before it.
        creator = caller_now(db, current_user)
        policy.require_creator(creator)
        patient.ward_id = creator.ward_id
        db.flush()

        audit.log_action(
            user_id=current_user.user_id,
            entity_type="PATIENT",
            entity_id=patient.id,
            action="CREATE",
            new_values=patient.to_dict(),
            reason=f"User {current_user.email} created patient",
        )
        response = patient_response(db, patient)

    return response


@router.get("", response_model=PatientList)
def list_patients(
    q: str = Query("", max_length=MAX_SEARCH),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=MAX_OFFSET),
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Patients the caller may open, newest first."""

    query = db.query(Patient).filter(policy.visible_patients(current_user))
    found = patient_matches(q)
    if found is not None:
        query = query.filter(found)
    page = query.order_by(Patient.created_at.desc(), Patient.id.desc()).offset(offset).limit(limit)

    return PatientList(
        total=query.count(),
        limit=limit,
        offset=offset,
        items=patient_responses(db, page.all()),
    )


@router.get("/{patient_id}", response_model=PatientResponse)
def get_patient(
    patient_id: str,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(get_current_user),
):
    """Get patient by ID."""
    
    repo = PatientRepository(db)
    patient = repo.get(patient_id)
    
    if not patient:
        raise ResourceNotFound("Patient", patient_id)
    policy.require_patient_access(db, current_user, patient)
    
    return patient_response(db, patient)


@router.patch("/{patient_id}", response_model=PatientResponse)
def move_patient(
    patient_id: str,
    request: PatientPatch,
    db: Session = Depends(get_db),
    current_user: CurrentUser = Depends(require_role("admin")),
):
    """Put a patient in a ward, or in none (admin only)."""
    with unit_of_work(db):
        lock_row(db, Patient, patient_id)  # so that the record names the ward it really left
        patient = PatientRepository(db).get(patient_id)
        if not patient:
            raise ResourceNotFound("Patient", patient_id)
        if request.ward_id is not None:
            require_ward_exists(db, request.ward_id)
        old = patient.ward_id
        if old != request.ward_id:
            patient.ward_id = request.ward_id
            AuditService(db).log_action(
                user_id=current_user.user_id,
                entity_type="PATIENT",
                entity_id=patient.id,
                action="UPDATE",
                old_values={"ward_id": old},
                new_values={"ward_id": request.ward_id},
                reason="Patient moved by an admin",
            )
        response = patient_response(db, patient)

    return response
