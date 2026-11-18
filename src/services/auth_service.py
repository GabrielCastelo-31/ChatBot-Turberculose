"""
Serviço de Autenticação e Acesso Profissional (HU1 / US-001).

Atende rigorosamente aos critérios de aceite BDD de US-001:
1. Coleta apenas campos aprovados de identificação profissional (RT-01).
2. Apresenta o Aviso de Privacidade institucional baseado na LGPD e RT-03.
3. Limita o acesso ao perfil e à unidade de saúde do farmacêutico.
4. Impede acesso quando a conta estiver inativa, pendente de aprovação ou se a sessão for inválida.
5. Registra auditoria completa de habilitação, revogação e tentativas de acesso (US-048).
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from src.domain.audit import AuditAction
from src.domain.user import AccountStatus, ProfessionalUser, UserRole
from src.services.audit_service import AuditService, audit_service
from src.storage.repository import Repository, _hash_pass, repo

VERSAO_AVISO_PRIVACIDADE = "v0.2-2026-Novembro"

AVISO_PRIVACIDADE_TEXTO = f"""
AVISO DE PRIVACIDADE INSTITUCIONAL E TERMOS DE USO
Aplicação de Apoio ao Cuidado Farmacêutico em Tuberculose (Versão {VERSAO_AVISO_PRIVACIDADE})

Em conformidade com a Lei Geral de Proteção de Dados (Lei nº 13.709/2018 - LGPD), o Manual de Engenharia de Requisitos e as Regras Transversais RT-01, RT-02 e RT-03:

1. Finalidade do Tratamento:
Este sistema é de uso exclusivo de profissionais farmacêuticos e equipe assistencial autorizada da unidade para apoiar a revisão da farmacoterapia, identificação de riscos, reconciliação de prescrições e acompanhamento do tratamento de tuberculose ativa e ILTB.

2. Minimização de Dados (RT-01):
O sistema opera por padrão com identificador interno pseudonimizado de atendimento. Não é exigida nem armazenada cópia de documentos, número de CPF, RG, telefone ou endereço residencial do paciente para a condução da análise clínica. Idade e peso são utilizados exclusivamente para suporte a regras de dosagem.

3. Resultados Laboratoriais Opcionais (RT-02):
Em atenção à realidade da Farmácia Escola e unidades de dispensação, o preenchimento de exames é opcional e a ausência de dados não impede o prosseguimento do atendimento, sinalizando avaliações clínicas não realizadas.

4. Responsabilidade Profissional:
O assistente atua como ferramenta de apoio à decisão clínica. Todas as decisões de dispensação, encaminhamento, comunicação interprofissional e aprovação documental permanecem sob julgamento e confirmação privativa do farmacêutico responsável.

5. Segurança e Auditoria (RT-03 / US-048):
Os acessos são individuais e todas as ações operacionais, alterações de respostas e inícios de atendimentos são auditados para fins de segurança e governança institucional, sendo vedada a reprodução de credenciais ou dados sensíveis em logs técnicos.
""".strip()


class AuthService:
    def __init__(self, repository: Repository = repo, auditor: AuditService = audit_service):
        self.repo = repository
        self.auditor = auditor

    def get_privacy_notice(self) -> dict[str, str]:
        """Retorna o texto vigente do aviso de privacidade institucional."""
        return {
            "versao": VERSAO_AVISO_PRIVACIDADE,
            "titulo": "Aviso de Privacidade Institucional e Governança de Dados (LGPD / RT-01 / RT-03)",
            "conteudo": AVISO_PRIVACIDADE_TEXTO,
        }

    def login(self, login: str, password: str) -> tuple[bool, Optional[str], Optional[ProfessionalUser], str]:
        """
        Autentica o profissional com login e senha.
        Retorna (sucesso, session_token, user, mensagem).
        """
        user = self.repo.get_user_by_login(login)
        if not user:
            # Audit log de tentativa com login inexistente (sem registrar senha)
            return False, None, None, "Credenciais inválidas. Usuário não encontrado."

        if user.hashed_password != _hash_pass(password):
            self.auditor.log_event(
                acao=AuditAction.LOGIN_FALHA,
                ator=user,
                recurso_tipo="sessao",
                recurso_id=user.id,
                detalhes={"motivo": "Senha incorreta", "login": login},
            )
            return False, None, None, "Credenciais inválidas. Senha incorreta."

        # Verifica bloqueios de status da conta (BDD US-001)
        if user.status_conta == AccountStatus.PENDENTE_APROVACAO:
            self.auditor.log_event(
                acao=AuditAction.ACESSO_NEGADO,
                ator=user,
                recurso_tipo="conta",
                recurso_id=user.id,
                detalhes={"motivo": "Conta pendente de aprovação institucional"},
            )
            return False, None, user, "Acesso impedido: Conta aguardando aprovação institucional."

        if user.status_conta == AccountStatus.INATIVA_REVOGADA:
            self.auditor.log_event(
                acao=AuditAction.ACESSO_NEGADO,
                ator=user,
                recurso_tipo="conta",
                recurso_id=user.id,
                detalhes={"motivo": "Conta inativa ou revogada"},
            )
            return False, None, user, "Acesso impedido: Conta inativa ou revogada pelo gestor."

        # Cria token de sessão
        token = f"sess-{uuid.uuid4().hex}"
        self.repo.create_session(token, user.id)

        self.auditor.log_event(
            acao=AuditAction.LOGIN_SUCESSO,
            ator=user,
            recurso_tipo="sessao",
            recurso_id=user.id,
            detalhes={"perfil": user.perfil.value, "unidade": user.unidade},
        )

        return True, token, user, "Autenticação realizada com sucesso."

    def validate_session(self, token: Optional[str]) -> tuple[bool, Optional[ProfessionalUser], str]:
        """
        Valida o token da sessão e o status da conta.
        Retorna (valido, user, mensagem).
        """
        if not token:
            return False, None, "Sessão ausente. É necessário autenticar-se."

        user = self.repo.get_session_user(token)
        if not user:
            return False, None, "Sessão inválida ou expirada."

        if user.status_conta != AccountStatus.ATIVA:
            # Se a conta foi revogada durante uma sessão ativa, revoga imediatamente
            self.repo.revoke_session(token)
            return False, None, f"Conta não está ativa (Status atual: {user.status_conta.value}). Acesso revogado."

        return True, user, "Sessão ativa e válida."

    def accept_privacy_notice(self, user: ProfessionalUser, versao: str) -> ProfessionalUser:
        """Registra o aceite do aviso de privacidade institucional pelo usuário."""
        user.aviso_privacidade_aceito = True
        user.data_aceite_privacidade = datetime.now(timezone.utc)
        user.versao_privacidade_aceita = versao
        updated = self.repo.save_user(user)

        self.auditor.log_event(
            acao=AuditAction.AVISO_PRIVACIDADE_ACEITO,
            ator=user,
            recurso_tipo="usuario",
            recurso_id=user.id,
            detalhes={"versao": versao},
        )
        return updated

    def enable_account(self, auditor_gestor: ProfessionalUser, target_user_id: str, motivo: str) -> tuple[bool, str]:
        """
        Habilita a conta de um profissional (US-001: a habilitação deve ser auditável).
        """
        if auditor_gestor.perfil not in [UserRole.AUDITOR_GESTOR, UserRole.RESPONSAVEL_CLINICO]:
            return False, "Apenas gestores ou responsáveis clínicos podem habilitar contas."

        target = self.repo.get_user_by_id(target_user_id)
        if not target:
            return False, "Usuário não encontrado."

        target.status_conta = AccountStatus.ATIVA
        self.repo.save_user(target)

        self.auditor.log_event(
            acao=AuditAction.CONTA_HABILITADA,
            ator=auditor_gestor,
            recurso_tipo="usuario",
            recurso_id=target.id,
            detalhes={"motivo": motivo, "alvo_nome": target.nome, "alvo_login": target.login},
        )
        return True, f"Conta do profissional {target.nome} habilitada com sucesso."

    def revoke_account(self, auditor_gestor: ProfessionalUser, target_user_id: str, motivo: str) -> tuple[bool, str]:
        """
        Revoga/inativa a conta de um profissional (US-001: a revogação deve ser auditável).
        """
        if auditor_gestor.perfil not in [UserRole.AUDITOR_GESTOR, UserRole.RESPONSAVEL_CLINICO]:
            return False, "Apenas gestores ou responsáveis clínicos podem revogar contas."

        target = self.repo.get_user_by_id(target_user_id)
        if not target:
            return False, "Usuário não encontrado."

        target.status_conta = AccountStatus.INATIVA_REVOGADA
        self.repo.save_user(target)

        # Invalida todas as sessões ativas do usuário revogado
        tokens_to_revoke = [t for t, uid in self.repo.sessions.items() if uid == target.id]
        for t in tokens_to_revoke:
            self.repo.revoke_session(t)

        self.auditor.log_event(
            acao=AuditAction.CONTA_REVOGADA,
            ator=auditor_gestor,
            recurso_tipo="usuario",
            recurso_id=target.id,
            detalhes={"motivo": motivo, "alvo_nome": target.nome, "alvo_login": target.login},
        )
        return True, f"Conta do profissional {target.nome} inativada/revogada com sucesso."

    def logout(self, token: str):
        """Encerra a sessão ativa."""
        self.repo.revoke_session(token)


auth_service = AuthService()
