"""
ATLAS — Change Request Routes
Upload and analyze Terraform plans.
"""
from __future__ import annotations

import hashlib
import json

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models import ChangeRequest, ChangeStatus, User
from app.schemas import ChangeRequestCreate, ChangeRequestDetail, ChangeRequestResponse
from app.services.discovery.terraform_parser import TerraformPlanParser
from app.services.consequence.analyzer import ConsequenceAnalyzer

router = APIRouter(prefix="/changes")
settings = get_settings()
logger = get_logger(__name__)


@router.get("/", response_model=list[ChangeRequestResponse], summary="List Changes")
async def list_changes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ChangeRequest).order_by(ChangeRequest.created_at.desc()).limit(50)
    )
    return result.scalars().all()


@router.post("/", response_model=ChangeRequestResponse, status_code=status.HTTP_201_CREATED, summary="Create Change")
async def create_change(
    change_in: ChangeRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Submit a Terraform plan for analysis.
    The plan is parsed synchronously; analysis is queued as a background task.
    """
    # Parse the Terraform plan
    parser = TerraformPlanParser()
    try:
        parsed = parser.parse(change_in.terraform_plan)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse Terraform plan: {str(exc)}",
        )

    change = ChangeRequest(
        created_by_id=current_user.id,
        title=change_in.title,
        description=change_in.description,
        terraform_plan=change_in.terraform_plan,
        parsed_changes=parsed,
        status=ChangeStatus.PENDING,
    )
    db.add(change)
    await db.commit()
    await db.refresh(change)

    logger.info("change_created", change_id=str(change.id), user_id=str(current_user.id))

    # Trigger synchronous analysis (in Phase 2 this will be a Celery task)
    try:
        change.status = ChangeStatus.ANALYZING
        await db.commit()

        analyzer = ConsequenceAnalyzer(db)
        await analyzer.analyze(change)

        change.status = ChangeStatus.ANALYZED
        await db.commit()
    except Exception as exc:
        logger.error("change_analysis_failed", change_id=str(change.id), error=str(exc))
        change.status = ChangeStatus.FAILED
        change.error_message = str(exc)
        await db.commit()

    await db.refresh(change)
    return change


@router.post("/upload", response_model=ChangeRequestResponse, status_code=status.HTTP_201_CREATED, summary="Upload Terraform Plan File")
async def upload_plan(
    title: str,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Upload a Terraform plan JSON file (from `terraform show -json tfplan`).
    Maximum file size: 10MB.
    """
    # Validate file type
    if not file.filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="Only JSON files are accepted")

    # Read and size check
    content = await file.read()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File too large. Maximum: {settings.MAX_UPLOAD_SIZE_MB}MB")

    # Parse JSON
    try:
        plan_json = json.loads(content)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid JSON: {exc}")

    # Delegate to the main create endpoint logic
    change_in = ChangeRequestCreate(title=title, terraform_plan=plan_json)
    return await create_change(change_in, db, current_user)


@router.get("/{change_id}", response_model=ChangeRequestDetail, summary="Get Change Detail")
async def get_change(
    change_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id)
        .options(selectinload(ChangeRequest.assessment))
    )
    change = result.scalar_one_or_none()
    if not change:
        raise HTTPException(status_code=404, detail="Change request not found")
    return change

