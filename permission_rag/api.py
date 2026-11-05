"""Thin FastAPI layer. Run: ADMIN_TOKEN=... uvicorn permission_rag.api:app

SECURITY NOTE: /ask trusts the ``user_id`` in the request body. That is a DEMO
shortcut. A real deployment must derive the user from a verified token (SSO/JWT);
otherwise anyone can claim to be an exec. The role-change endpoint is protected by
an admin token and is disabled unless ADMIN_TOKEN is set.
"""

import hmac
import os
from typing import List, Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from .directory import UnknownUser
from .rag import RagSystem
from .system import build_system


class AskRequest(BaseModel):
    """Body of POST /ask."""
    user_id: str
    question: str


class AskResponse(BaseModel):
    """Answer plus the evidence trail."""
    answer: str
    citations: List[str]
    refused: bool
    chunks_sent: List[str]


class RoleChange(BaseModel):
    """Body of POST /users/{id}/role."""
    role: str
    accounts: Optional[List[str]] = None


def create_app(system: Optional[RagSystem] = None) -> FastAPI:
    """Build the app around a RagSystem (defaults to the sample data)."""
    rag = system or build_system()[0]
    if os.environ.get("AUDIT_LOG"):
        rag.audit.path = os.environ["AUDIT_LOG"]   # one JSON line per question: who asked, what the model saw
    app = FastAPI(title="Permission-Aware RAG")

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "chunks": rag.store.count()}

    @app.post("/ask", response_model=AskResponse)
    def ask(req: AskRequest) -> AskResponse:
        try:
            a = rag.ask(req.user_id, req.question)
        except UnknownUser:
            raise HTTPException(status_code=401, detail="unknown user")
        return AskResponse(answer=a.text, citations=a.citations, refused=a.refused, chunks_sent=a.chunk_ids_sent)

    @app.post("/users/{user_id}/role")
    def change_role(user_id: str, body: RoleChange, x_admin_token: str = Header(default="")) -> dict:
        expected = os.environ.get("ADMIN_TOKEN", "")
        if not expected:
            raise HTTPException(status_code=403, detail="role changes are disabled (ADMIN_TOKEN not set)")
        if not hmac.compare_digest(x_admin_token, expected):
            raise HTTPException(status_code=403, detail="bad admin token")
        try:
            u = rag.directory.set_role(user_id, body.role, body.accounts)
        except UnknownUser:
            raise HTTPException(status_code=404, detail="unknown user")
        return {"user_id": u.id, "role": u.role, "accounts": list(u.accounts)}

    return app


app = create_app()
