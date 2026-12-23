"""Laptop-scale search. Only authorized, cleaned records enter the in-memory index."""

from threading import Lock
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from backend.app.api.auth import DB, User, audit
from backend.app.services.retrieval import Citation, retrieve, shared_library, verify_quotes
from ml.inference.adapters import AdapterManager, ModelBusyError
from ml.inference.local import LocalModel, respond
from ml.inference.retrieval import Source

router = APIRouter(prefix="/api", tags=["retrieval"])


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=800)


@router.post("/search")
def search(body: Question, request: Request, db: DB, user: User) -> list[Citation]:
    matches = retrieve(
        db, user, body.question, embeddings=request.app.state.settings.enable_embeddings
    )
    audit(db, request, user, "source.search")
    return matches


class LocalGenerator:
    """One lazy read-only Stage B model per process, with serialized MPS access."""

    def __init__(self, manager: AdapterManager | None = None):
        self.lock = Lock()
        self._model = None
        self.manager = manager

    @property
    def model(self):
        if self.manager is not None:
            return self.manager._backend
        return self._model

    @model.setter
    def model(self, value):
        self._model = value

    def __call__(self, messages):
        if self.manager is not None:
            try:
                return self.manager.generate_shared(messages, blocking=False)
            except ModelBusyError:
                raise HTTPException(503, "Local model busy", headers={"Retry-After": "5"}) from None
        if not self.lock.acquire(blocking=False):
            raise HTTPException(503, "Local model busy", headers={"Retry-After": "5"})
        try:
            if self._model is None:
                self._model = LocalModel()
            return self._model.generate(messages)
        finally:
            self.lock.release()


class Preview(BaseModel):
    status: str
    sources: list[Citation]


@router.post("/search/preview")
def preview(body: Question, request: Request, db: DB, user: User) -> Preview:
    """Experimental citation selection. Withhold unverified generated claims."""
    if not request.app.state.settings.enable_inference:
        raise HTTPException(503, "Local inference disabled")
    request.app.state.limits.check("preview", user.id, 10)
    matches = retrieve(
        db, user, body.question, embeddings=request.app.state.settings.enable_embeddings
    )
    # Use neutral labels instead of interpolating untrusted filenames into the prompt.
    sources = [Source("record", str(i), match.quote) for i, match in enumerate(matches, 1)]
    try:
        reply = respond(body.question, sources, request.app.state.generate)
    except ValueError:
        raise HTTPException(422, "Question or evidence failed validation") from None
    except (RuntimeError, ImportError, OSError):
        raise HTTPException(503, "Local inference unavailable") from None
    audit(db, request, user, "source.preview")
    selected = [matches[int(tag[1:]) - 1] for tag in reply.citations]
    if selected and not verify_quotes(db, user, selected):
        return Preview(status="not_found", sources=[])
    return Preview(status=reply.status, sources=selected)


@router.get("/shared/{passage_id}")
def shared_view(passage_id: UUID, request: Request, db: DB, user: User) -> Citation:
    if not request.app.state.settings.enable_shared:
        raise HTTPException(404, "Resource not found")
    try:
        record = shared_library().get(passage_id)
    except (OSError, ValueError):
        raise HTTPException(503, "Shared library unavailable") from None
    if record is None:
        raise HTTPException(404, "Resource not found")
    audit(db, request, user, "shared.view", passage_id)
    return record
