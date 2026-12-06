import logging

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from . import models, schemas
from .ai import AIServiceError, GeminiClient, get_gemini_client
from .db import get_db
from .deps import get_current_admin, get_current_user
from .ingest import (
    ExtractedDocument,
    IngestError,
    extract_file,
    fetch_link_text,
)
from .security_log import log_event

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


def _initial_status(current_user: models.User) -> models.KnowledgeStatus:
    """Admin additions are trusted; member submissions wait for review."""
    if current_user.is_admin:
        return models.KnowledgeStatus.APPROVED
    return models.KnowledgeStatus.PENDING


def _get_document(
    db: Session, document_id: int
) -> models.KnowledgeDocument:
    document = db.scalar(
        select(models.KnowledgeDocument)
        .options(joinedload(models.KnowledgeDocument.owner))
        .where(models.KnowledgeDocument.id == document_id)
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def get_visible_document(
    db: Session, document_id: int, current_user: models.User
) -> models.KnowledgeDocument:
    """Approved docs are shared; pending/rejected docs stay private to their owner."""
    document = _get_document(db, document_id)
    if (
        document.status != models.KnowledgeStatus.APPROVED
        and not current_user.is_admin
        and document.owner_id != current_user.id
    ):
        # Behave as if the document does not exist so statuses do not leak.
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def _embed(ai: GeminiClient, title: str, content: str) -> list[float]:
    try:
        return ai.embed(f"{title}\n{content}", "RETRIEVAL_DOCUMENT")
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def _store_extracted(
    db: Session,
    current_user: models.User,
    ai: GeminiClient,
    extracted: ExtractedDocument,
) -> models.KnowledgeDocument:
    embedding = _embed(ai, extracted.title, extracted.content)
    document = models.KnowledgeDocument(
        owner_id=current_user.id,
        title=extracted.title,
        content=extracted.content,
        embedding=embedding,
        status=_initial_status(current_user),
        source_type=extracted.source_type,
        source_url=extracted.source_url,
        source_filename=extracted.source_filename,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.post(
    "",
    response_model=schemas.KnowledgeRead,
    status_code=status.HTTP_201_CREATED,
)
def create_document(
    payload: schemas.KnowledgeCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    embedding = _embed(ai, payload.title, payload.content)
    document = models.KnowledgeDocument(
        owner_id=current_user.id,
        title=payload.title,
        content=payload.content,
        embedding=embedding,
        status=_initial_status(current_user),
        source_type=models.KnowledgeSource.MANUAL,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.post(
    "/import/file",
    response_model=schemas.KnowledgeRead,
    status_code=status.HTTP_201_CREATED,
)
async def import_file(
    request: Request,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    """Upload a PDF, DOCX, or XLSX and turn its text into a knowledge document."""
    data = await file.read()
    try:
        extracted = extract_file(file.filename or "upload", data, title)
    except IngestError as exc:
        log_event(
            "knowledge.import_rejected",
            request,
            level=logging.WARNING,
            source="file",
            filename=file.filename,
            reason=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _store_extracted(db, current_user, ai, extracted)


@router.post(
    "/import/link",
    response_model=schemas.KnowledgeRead,
    status_code=status.HTTP_201_CREATED,
)
def import_link(
    payload: schemas.KnowledgeLinkCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    """Fetch a public page and use its readable text as a knowledge document."""
    try:
        extracted = fetch_link_text(str(payload.url), payload.title)
    except IngestError as exc:
        # Do not log the URL: query strings can carry tokens.
        log_event(
            "knowledge.import_rejected",
            request,
            level=logging.WARNING,
            source="link",
            reason=str(exc),
        )
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _store_extracted(db, current_user, ai, extracted)


@router.get("", response_model=schemas.Paginated[schemas.KnowledgeRead])
def list_documents(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, min_length=1),
    status_filter: models.KnowledgeStatus | None = Query(None, alias="status"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    filters = []
    if not current_user.is_admin:
        # Shared approved knowledge plus the member's own pending/rejected rows.
        filters.append(
            or_(
                models.KnowledgeDocument.status == models.KnowledgeStatus.APPROVED,
                models.KnowledgeDocument.owner_id == current_user.id,
            )
        )
    if status_filter is not None:
        filters.append(models.KnowledgeDocument.status == status_filter)
    if q is not None:
        pattern = f"%{q}%"
        filters.append(
            or_(
                models.KnowledgeDocument.title.ilike(pattern),
                models.KnowledgeDocument.content.ilike(pattern),
            )
        )

    total = db.scalar(
        select(func.count())
        .select_from(models.KnowledgeDocument)
        .where(*filters)
    ) or 0
    documents = db.scalars(
        select(models.KnowledgeDocument)
        .options(joinedload(models.KnowledgeDocument.owner))
        .where(*filters)
        .order_by(models.KnowledgeDocument.id.desc())
        .offset(skip)
        .limit(limit)
    ).all()
    return schemas.Paginated(items=documents, total=total, skip=skip, limit=limit)


@router.get("/{document_id}", response_model=schemas.KnowledgeRead)
def get_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    return get_visible_document(db, document_id, current_user)


@router.patch("/{document_id}", response_model=schemas.KnowledgeRead)
def update_document(
    document_id: int,
    payload: schemas.KnowledgeUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    document = get_visible_document(db, document_id, current_user)
    if not current_user.is_admin and document.owner_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner or an admin can edit it",
        )

    new_title = payload.title if payload.title is not None else document.title
    new_content = (
        payload.content if payload.content is not None else document.content
    )
    changed = new_title != document.title or new_content != document.content
    embedding = None
    if changed:
        # Compute first: a failed embedding must not leave a half-edited row.
        embedding = _embed(ai, new_title, new_content)

    if changed:
        document.title = new_title
        document.content = new_content
        document.embedding = embedding
        if not current_user.is_admin:
            # Edited content must be reviewed again before it is trusted.
            document.status = models.KnowledgeStatus.PENDING
    db.commit()
    db.refresh(document)
    return document


@router.post("/{document_id}/approve", response_model=schemas.KnowledgeRead)
def approve_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin),
):
    document = _get_document(db, document_id)
    if document.status == models.KnowledgeStatus.APPROVED:
        return document
    if document.status != models.KnowledgeStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a pending document can be approved",
        )
    document.status = models.KnowledgeStatus.APPROVED
    db.commit()
    db.refresh(document)
    log_event(
        "knowledge.approved",
        request,
        document_id=document.id,
        actor=current_user.email,
    )
    return document


@router.post("/{document_id}/reject", response_model=schemas.KnowledgeRead)
def reject_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_admin),
):
    document = _get_document(db, document_id)
    if document.status == models.KnowledgeStatus.REJECTED:
        return document
    if document.status != models.KnowledgeStatus.PENDING:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only a pending document can be rejected",
        )
    document.status = models.KnowledgeStatus.REJECTED
    db.commit()
    db.refresh(document)
    log_event(
        "knowledge.rejected",
        request,
        document_id=document.id,
        actor=current_user.email,
    )
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Deleting from the shared source of truth is an admin-only action."""
    document = get_visible_document(db, document_id, current_user)
    if not current_user.is_admin:
        log_event(
            "knowledge.delete_denied",
            request,
            level=logging.WARNING,
            document_id=document.id,
            actor=current_user.email,
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required to delete knowledge documents",
        )
    db.delete(document)
    db.commit()
    log_event(
        "knowledge.deleted",
        request,
        document_id=document_id,
        actor=current_user.email,
    )
