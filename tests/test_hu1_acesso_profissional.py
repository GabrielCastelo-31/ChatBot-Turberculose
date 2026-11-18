"""
Testes Automatizados para a História de Usuário 1 (HU1 / US-001):
Acesso Profissional Autorizado e Governança de Contas.

Critérios BDD avaliados:
1. Dado que a política institucional de cadastro foi aprovada,
   quando a conta do farmacêutico for habilitada,
   então o sistema deve coletar apenas os campos aprovados (RT-01),
   apresentar o aviso de privacidade e limitar o acesso ao perfil e unidade.
2. Dado que a conta está inativa, não aprovada ou a sessão é inválida,
   quando tentar acessar,
   então deve impedir o acesso aos atendimentos.
3. A habilitação e a revogação de contas devem ser auditáveis (US-048 / RT-03).
"""

import pytest
from src.domain.audit import AuditAction
from src.domain.user import AccountStatus, ProfessionalUser, UserRole
from src.services.auth_service import AuthService
from src.services.audit_service import AuditService
from src.storage.repository import Repository, _hash_pass


@pytest.fixture
def clean_services():
    """Cria repositório e serviços isolados para os testes."""
    repo = Repository()
    auditor = AuditService(repository=repo)
    auth = AuthService(repository=repo, auditor=auditor)
    return repo, auditor, auth


class TestHU1AcessoProfissional:

    def test_login_sucesso_com_conta_ativa(self, clean_services):
        """Cenário 1: Farmacêutico com conta ativa realiza login e recebe token de sessão."""
        repo, auditor, auth = clean_services

        sucesso, token, user, msg = auth.login("mariana.farm", "senha123")

        assert sucesso is True
        assert token is not None
        assert token.startswith("sess-")
        assert user.nome == "Dra. Mariana Souza (Fictícia)"
        assert user.perfil == UserRole.FARMACEUTICO
        assert user.unidade == "Farmácia Escola Darcy Ribeiro - UnB"
        assert user.status_conta == AccountStatus.ATIVA
        assert "sucesso" in msg.lower()

        # Verifica log de auditoria gerado
        logs = auditor.list_logs(acao=AuditAction.LOGIN_SUCESSO)
        assert len(logs) >= 1
        assert logs[-1].ator_id == user.id

    def test_apresentacao_e_aceite_aviso_privacidade(self, clean_services):
        """Cenário 2: Apresentação do aviso LGPD e validação do aceite antes de atender."""
        repo, auditor, auth = clean_services

        # Dr. Lucas é um usuário ativo que ainda não aceitou o aviso
        user = repo.get_user_by_login("lucas.novo")
        assert user.aviso_privacidade_aceito is False

        # Verifica bloqueio de conduzir atendimentos antes do aceite
        pode, motivo = user.pode_acessar_atendimentos()
        assert pode is False
        assert "Aviso de Privacidade" in motivo

        # Carrega o aviso institucional
        notice = auth.get_privacy_notice()
        assert "LGPD" in notice["titulo"]
        assert "Minimização de Dados (RT-01)" in notice["conteudo"]

        # Aceita o aviso
        user_atualizado = auth.accept_privacy_notice(user, versao=notice["versao"])
        assert user_atualizado.aviso_privacidade_aceito is True
        assert user_atualizado.data_aceite_privacidade is not None

        # Agora deve estar apto a conduzir atendimentos
        pode_agora, _ = user_atualizado.pode_acessar_atendimentos()
        assert pode_agora is True

        # Verifica auditoria do aceite
        logs = auditor.list_logs(acao=AuditAction.AVISO_PRIVACIDADE_ACEITO)
        assert len(logs) >= 1
        assert logs[-1].ator_id == user.id

    def test_bloqueio_conta_pendente_aprovacao(self, clean_services):
        """Cenário 3: Dado que a conta está pendente de aprovação, acesso é bloqueado."""
        repo, auditor, auth = clean_services

        sucesso, token, user, msg = auth.login("beatriz.pendente", "senha123")

        assert sucesso is False
        assert token is None
        assert "aguardando aprovação" in msg.lower()

        # Verifica log de auditoria de acesso negado
        logs = auditor.list_logs(acao=AuditAction.ACESSO_NEGADO)
        assert len(logs) >= 1
        assert logs[-1].detalhes["motivo"] == "Conta pendente de aprovação institucional"

    def test_bloqueio_conta_inativa_revogada(self, clean_services):
        """Cenário 4: Dado que a conta está inativa/revogada, acesso é bloqueado."""
        repo, auditor, auth = clean_services

        sucesso, token, user, msg = auth.login("roberto.revogado", "senha123")

        assert sucesso is False
        assert token is None
        assert "inativa ou revogada" in msg.lower()

        logs = auditor.list_logs(acao=AuditAction.ACESSO_NEGADO)
        assert len(logs) >= 1
        assert logs[-1].detalhes["motivo"] == "Conta inativa ou revogada"

    def test_bloqueio_credenciais_incorretas(self, clean_services):
        """Cenário 5: Senha incorreta impede login e registra falha sem vazar senha."""
        repo, auditor, auth = clean_services

        sucesso, token, user, msg = auth.login("mariana.farm", "senha_errada_999")

        assert sucesso is False
        assert token is None
        assert "Credenciais inválidas" in msg

        logs = auditor.list_logs(acao=AuditAction.LOGIN_FALHA)
        assert len(logs) >= 1
        # Confere que a senha digitada NÃO foi para os logs de auditoria (RT-03)
        assert "senha_errada_999" not in str(logs[-1].detalhes)

    def test_sessao_invalida_ou_expirada(self, clean_services):
        """Cenário 6: Validação de token com token nulo ou inexistente."""
        repo, auditor, auth = clean_services

        valido, user, msg = auth.validate_session("token-inexistente-123")
        assert valido is False
        assert user is None
        assert "inválida ou expirada" in msg

        valido_none, _, msg_none = auth.validate_session(None)
        assert valido_none is False
        assert "Sessão ausente" in msg_none

    def test_habilitacao_e_revogacao_auditaveis(self, clean_services):
        """Cenário 7: Gestor habilita e revoga contas, gerando eventos rastreáveis."""
        repo, auditor, auth = clean_services

        auditor_user = repo.get_user_by_login("ana.auditoria")
        alvo = repo.get_user_by_login("beatriz.pendente")

        # 1. Habilitar conta
        sucesso_hab, msg_hab = auth.enable_account(
            auditor_gestor=auditor_user,
            target_user_id=alvo.id,
            motivo="Documentação de admissão conferida e aprovada",
        )
        assert sucesso_hab is True
        assert alvo.status_conta == AccountStatus.ATIVA

        logs_hab = auditor.list_logs(acao=AuditAction.CONTA_HABILITADA)
        assert len(logs_hab) >= 1
        assert logs_hab[-1].ator_id == auditor_user.id
        assert logs_hab[-1].detalhes["motivo"] == "Documentação de admissão conferida e aprovada"

        # 2. Revogar conta
        sucesso_rev, msg_rev = auth.revoke_account(
            auditor_gestor=auditor_user,
            target_user_id=alvo.id,
            motivo="Término do período de atuação na unidade",
        )
        assert sucesso_rev is True
        assert alvo.status_conta == AccountStatus.INATIVA_REVOGADA

        logs_rev = auditor.list_logs(acao=AuditAction.CONTA_REVOGADA)
        assert len(logs_rev) >= 1
        assert logs_rev[-1].ator_id == auditor_user.id
        assert logs_rev[-1].detalhes["motivo"] == "Término do período de atuação na unidade"
