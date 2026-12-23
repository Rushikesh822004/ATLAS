"""
ATLAS — Change Request Routes (Module 01)
Upload, analyze, list demo scenarios, and manage Terraform plans with dual-digest
idempotency, revision tracking, and audit logging.
"""
from __future__ import annotations

import json
import uuid
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.routes.auth import get_current_user, require_role, resolve_user_tenant_id
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.models import ChangeAssessment, ChangeRequest, ChangeStatus, User
from app.schemas import ChangeRequestCreate, ChangeRequestDetail, ChangeRequestResponse
from app.services.audit import record_audit_event
from app.services.consequence.analyzer import ConsequenceAnalyzer
from app.services.demo_scenarios import DEMO_SCENARIOS
from app.services.discovery.terraform_parser import TerraformPlanParser

router = APIRouter(prefix="/changes")
settings = get_settings()
logger = get_logger(__name__)


@router.get("/scenarios", summary="List Built-in Beginner Scenarios (A-E)")
async def list_demo_scenarios(current_user: User = Depends(get_current_user)):
    """Return realistic self-contained Terraform demonstration scenarios requiring zero AWS credentials."""
    return {"scenarios": DEMO_SCENARIOS, "total": len(DEMO_SCENARIOS)}


@router.get("/", response_model=list[ChangeRequestResponse], summary="List Changes")
async def list_changes(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.tenant_id == tenant_id, ChangeRequest.is_active_revision.is_(True))
        .order_by(ChangeRequest.created_at.desc())
        .limit(50)
    )
    return result.scalars().all()


@router.post("/", response_model=ChangeRequestResponse, status_code=status.HTTP_201_CREATED, summary="Create Change")
async def create_change(
    change_in: ChangeRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    """
    Submit a Terraform plan JSON for parsing and full consequence analysis.
    """
    parser = TerraformPlanParser()
    try:
        raw_hmac = parser.compute_raw_hmac(change_in.terraform_plan)
        parsed = parser.parse(change_in.terraform_plan)
        redacted_checksum = parsed.get("redacted_checksum", "")
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse Terraform plan JSON: {str(exc)}",
        )

    tenant_id = resolve_user_tenant_id(current_user)

    # Dual-Digest Idempotency Check
    existing_stmt = select(ChangeRequest).where(
        ChangeRequest.tenant_id == tenant_id,
        ChangeRequest.created_by_id == current_user.id,
        ChangeRequest.raw_content_hmac == raw_hmac,
        ChangeRequest.is_active_revision.is_(True),
    )
    existing_res = await db.execute(existing_stmt)
    existing = existing_res.scalar_one_or_none()

    if existing and not change_in.force_reanalysis:
        logger.info("idempotent_change_submission", change_id=str(existing.id), raw_hmac=raw_hmac)
        return existing

    if existing and change_in.force_reanalysis:
        existing.is_active_revision = False
        revision_number = existing.revision_number + 1
        parent_change_id = existing.id
    else:
        revision_number = 1
        parent_change_id = None

    change = ChangeRequest(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        created_by_id=current_user.id,
        parent_change_id=parent_change_id,
        revision_number=revision_number,
        is_active_revision=True,
        raw_content_hmac=raw_hmac,
        redacted_checksum=redacted_checksum,
        title=change_in.title,
        description=change_in.description,
        terraform_plan=change_in.terraform_plan,
        parsed_changes=parsed,
        status=ChangeStatus.PENDING,
    )
    db.add(change)
    await db.commit()
    await db.refresh(change)

    logger.info("change_created", change_id=str(change.id), user_id=str(current_user.id), revision=revision_number)

    # Execute Consequence Analysis synchronously
    try:
        change.status = ChangeStatus.ANALYZING
        await db.commit()

        analyzer = ConsequenceAnalyzer(db)
        assessment = await analyzer.analyze(change)

        change.status = ChangeStatus.ANALYZED
        await record_audit_event(
            db=db,
            user=current_user,
            action="change_analyzed",
            resource_type="change_request",
            resource_id=str(change.id),
            after_state={
                "title": change.title,
                "risk_score": assessment.risk_score,
                "risk_level": assessment.risk_level.value,
                "revision": revision_number,
            },
        )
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
    request: Request,
    title: str,
    file: UploadFile = File(...),
    force_reanalysis: bool | None = False,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_role("admin", "engineer")),
):
    """Upload a Terraform plan JSON file exported via `terraform show -json tfplan` (Max 10MB)."""
    if not file.filename or not file.filename.lower().endswith(".json"):
        raise HTTPException(
            status_code=400,
            detail="Only Terraform plan '.json' files are accepted (export using `terraform show -json tfplan > tfplan.json`).",
        )

    allowed_content_types = {"application/json", "text/json", "text/plain", "application/octet-stream"}
    raw_ct = (file.content_type or "").split(";")[0].strip().lower()
    if raw_ct and raw_ct not in allowed_content_types:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported upload content type '{raw_ct}'. Expected application/json.",
        )

    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > max_bytes:
                raise HTTPException(status_code=413, detail=f"File too large. Maximum: {settings.MAX_UPLOAD_SIZE_MB}MB")
        except ValueError:
            pass

    chunks: list[bytes] = []
    total_bytes = 0
    chunk_size = 65536
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_bytes += len(chunk)
        if total_bytes > max_bytes:
            raise HTTPException(status_code=413, detail=f"File too large. Maximum: {settings.MAX_UPLOAD_SIZE_MB}MB")
        chunks.append(chunk)
    content = b"".join(chunks)

    try:
        plan_json = json.loads(content)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid JSON syntax at line {exc.lineno}: {exc.msg}. Ensure the file is valid Terraform JSON, not raw .tf HCL.",
        )

    change_in = ChangeRequestCreate(title=title, terraform_plan=plan_json, force_reanalysis=force_reanalysis)
    return await create_change(change_in, db, current_user)


@router.get("/{change_id}", response_model=ChangeRequestDetail, summary="Get Change Detail")
async def get_change(
    change_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    tenant_id = resolve_user_tenant_id(current_user)
    result = await db.execute(
        select(ChangeRequest)
        .where(ChangeRequest.id == change_id, ChangeRequest.tenant_id == tenant_id)
        .options(
            selectinload(ChangeRequest.assessment).selectinload(ChangeAssessment.risk_findings),
            selectinload(ChangeRequest.passport),
        )
    )
    change = result.scalar_one_or_none()
    if not change:
        raise HTTPException(status_code=404, detail="Change request not found")
    return change
