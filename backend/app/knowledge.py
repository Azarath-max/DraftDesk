from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import models, schemas
from .ai import AIServiceError, GeminiClient, get_gemini_client
from .db import get_db
from .deps import get_current_user

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


def get_owned_document(
    db: Session, document_id: int, owner_id: int
) -> models.KnowledgeDocument:
    document = db.scalar(
        select(models.KnowledgeDocument).where(
            models.KnowledgeDocument.id == document_id,
            models.KnowledgeDocument.owner_id == owner_id,
        )
    )
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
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
    try:
        embedding = ai.embed(
            f"{payload.title}\n{payload.content}", "RETRIEVAL_DOCUMENT"
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    document = models.KnowledgeDocument(
        owner_id=current_user.id,
        title=payload.title,
        content=payload.content,
        embedding=embedding,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


@router.get("", response_model=schemas.Paginated[schemas.KnowledgeRead])
def list_documents(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    q: str | None = Query(None, min_length=1),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    filters = [models.KnowledgeDocument.owner_id == current_user.id]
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
    return get_owned_document(db, document_id, current_user.id)


@router.patch("/{document_id}", response_model=schemas.KnowledgeRead)
def update_document(
    document_id: int,
    payload: schemas.KnowledgeUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
    ai: GeminiClient = Depends(get_gemini_client),
):
    document = get_owned_document(db, document_id, current_user.id)
    if payload.title is not None:
        document.title = payload.title
    if payload.content is not None:
        document.content = payload.content
    if payload.title is not None or payload.content is not None:
        try:
            document.embedding = ai.embed(
                f"{document.title}\n{document.content}", "RETRIEVAL_DOCUMENT"
            )
        except AIServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
    db.commit()
    db.refresh(document)
    return document


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    document = get_owned_document(db, document_id, current_user.id)
    db.delete(document)
    db.commit()
