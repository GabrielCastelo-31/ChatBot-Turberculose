"""
Rotas de Autenticação, Controle de Acesso e Governança de Contas (HU1 / US-001).
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel

from src.api.deps import get_current_user
from src.domain.user import AccountStatus, ProfessionalUser, UserRole
from src.services.auth_service import auth_service

router = APIRouter(prefix="/api/auth", tags=["Autenticação e Acesso Profissional"])


class LoginRequest(BaseModel):
    login: str
    password: str


class LoginResponse(BaseModel):
    sucesso: bool
    token: Optional[str] = None
    mensagem: str
    usuario: Optional[dict] = None


class PrivacyAcceptRequest(BaseModel):
    versao: str


class AccountActionRequest(BaseModel):
    motivo: str


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response):
    """
    Realiza login com validação de credenciais, status da conta e política de acesso.
    """
    sucesso, token, user, msg = auth_service.login(payload.login, payload.password)
    if not sucesso or not token or not user:
        # Se foi bloqueado por conta inativa ou pendente, retornar 403
        if "impedid" in msg.lower() or "aguardando" in msg.lower() or "inativa" in msg.lower():
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=msg)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=msg)

    # Define cookie HTTPOnly para conveniência no navegador
    response.set_cookie(
        key="session_token",
        value=token,
        httponly=True,
        samesite="lax",
    )

    return LoginResponse(
        sucesso=True,
        token=token,
        mensagem=msg,
        usuario={
            "id": user.id,
            "nome": user.nome,
            "registro_profissional": user.registro_profissional,
            "login": user.login,
            "perfil": user.perfil.value,
            "unidade": user.unidade,
            "status_conta": user.status_conta.value,
            "aviso_privacidade_aceito": user.aviso_privacidade_aceito,
        },
    )


@router.get("/me")
def get_me(user: ProfessionalUser = Depends(get_current_user)):
    """Retorna os dados cadastrais mínimos do profissional autenticado (RT-01)."""
    pode_atender, msg_atendimento = user.pode_acessar_atendimentos()
    return {
        "id": user.id,
        "nome": user.nome,
        "registro_profissional": user.registro_profissional,
        "login": user.login,
        "perfil": user.perfil.value,
        "unidade": user.unidade,
        "status_conta": user.status_conta.value,
        "aviso_privacidade_aceito": user.aviso_privacidade_aceito,
        "data_aceite_privacidade": user.data_aceite_privacidade,
        "pode_atender": pode_atender,
        "mensagem_atendimento": msg_atendimento,
    }


@router.post("/logout")
def logout(response: Response, user: ProfessionalUser = Depends(get_current_user)):
    """Encerra a sessão ativa do usuário."""
    response.delete_cookie("session_token")
    return {"mensagem": "Sessão encerrada com sucesso."}


@router.get("/privacy-notice")
def get_privacy_notice():
    """Retorna o texto oficial do Aviso de Privacidade institucional (LGPD / RT-01 / RT-03)."""
    return auth_service.get_privacy_notice()


@router.post("/privacy-notice/accept")
def accept_privacy_notice(
    payload: PrivacyAcceptRequest,
    user: ProfessionalUser = Depends(get_current_user),
):
    """Registra o consentimento/aceite do Aviso de Privacidade pelo profissional."""
    atualizado = auth_service.accept_privacy_notice(user, payload.versao)
    return {
        "mensagem": "Aviso de privacidade aceito com sucesso.",
        "versao": atualizado.versao_privacidade_aceita,
        "data_aceite": atualizado.data_aceite_privacidade,
    }


# Rotas de Gestão de Contas (US-001: Habilitação e revogação auditáveis)
@router.get("/users")
def list_users(user: ProfessionalUser = Depends(get_current_user)):
    """Lista usuários para fins de auditoria e teste de revogação/habilitação."""
    users = auth_service.repo.list_users()
    return [
        {
            "id": u.id,
            "nome": u.nome,
            "registro_profissional": u.registro_profissional,
            "login": u.login,
            "perfil": u.perfil.value,
            "unidade": u.unidade,
            "status_conta": u.status_conta.value,
            "aviso_privacidade_aceito": u.aviso_privacidade_aceito,
        }
        for u in users
    ]


@router.post("/users/{target_user_id}/enable")
def enable_user_account(
    target_user_id: str,
    payload: AccountActionRequest,
    user: ProfessionalUser = Depends(get_current_user),
):
    """Habilita a conta de um usuário (Gera log de auditoria)."""
    sucesso, msg = auth_service.enable_account(user, target_user_id, payload.motivo)
    if not sucesso:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    return {"mensagem": msg}


@router.post("/users/{target_user_id}/revoke")
def revoke_user_account(
    target_user_id: str,
    payload: AccountActionRequest,
    user: ProfessionalUser = Depends(get_current_user),
):
    """Revoga/inativa a conta de um usuário (Gera log de auditoria)."""
    sucesso, msg = auth_service.revoke_account(user, target_user_id, payload.motivo)
    if not sucesso:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=msg)
    return {"mensagem": msg}
