"""
Injeção de Dependências e Segurança para FastAPI.
"""

from typing import Optional
from fastapi import Header, HTTPException, Request, status

from src.domain.user import ProfessionalUser
from src.services.auth_service import AuthService, auth_service


def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(None),
) -> ProfessionalUser:
    """
    Extrai e valida a sessão do usuário a partir do Header Authorization ou do Cookie de sessão.
    Garante que a conta esteja ativa (US-001).
    """
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization[7:].strip()
    elif "session_token" in request.cookies:
        token = request.cookies.get("session_token")

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Autenticação obrigatória. Nenhuma sessão ativa informada.",
        )

    valido, user, mensagem = auth_service.validate_session(token)
    if not valido or not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=mensagem,
        )

    return user
