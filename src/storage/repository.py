"""
Repositório de Dados e Persistência Protegida (RT-01, RT-03).

Gerencia persistência de Usuários, Sessões, Atendimentos e Logs de Auditoria.
Inclui dados fictícios iniciais para validação e testes conforme cronograma.
"""

import hashlib
import json
import os
import threading
from datetime import datetime, timezone
from typing import Optional

from src.domain.attendance import Attendance
from src.domain.audit import AuditAction, AuditLog
from src.domain.user import AccountStatus, ProfessionalUser, UserRole


def _hash_pass(password: str) -> str:
    """Gera hash SHA-256 seguro com salt fixo para ambiente de desenvolvimento."""
    salt = "tb_cuidado_farmaceutico_2026"
    return hashlib.sha256(f"{salt}_{password}".encode("utf-8")).hexdigest()


class Repository:
    """Repositório thread-safe para armazenamento protegido em memória/arquivo."""

    def __init__(self, persistence_file: Optional[str] = None):
        self._lock = threading.RLock()
        self.persistence_file = persistence_file
        self.users: dict[str, ProfessionalUser] = {}
        self.users_by_login: dict[str, str] = {}  # login -> user_id
        self.sessions: dict[str, str] = {}        # token -> user_id
        self.attendances: dict[str, Attendance] = {}
        self.audit_logs: list[AuditLog] = []
        self._attendance_counter = 1

        self._seed_initial_mock_data()

    def _seed_initial_mock_data(self):
        """Popula profissionais fictícios para testes e demonstrações (RT-01/RT-03)."""
        mock_users = [
            ProfessionalUser(
                id="usr-farm-01",
                nome="Dra. Mariana Souza (Fictícia)",
                registro_profissional="CRF-DF 8492",
                login="mariana.farm",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.FARMACEUTICO,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.ATIVA,
                aviso_privacidade_aceito=True,
                data_aceite_privacidade=datetime.now(timezone.utc),
                versao_privacidade_aceita="v0.2-2026",
            ),
            ProfessionalUser(
                id="usr-farm-novo",
                nome="Dr. Lucas Oliveira (Fictício)",
                registro_profissional="CRF-DF 9231",
                login="lucas.novo",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.FARMACEUTICO,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.ATIVA,
                aviso_privacidade_aceito=False,  # Para testar exigência do aceite do aviso
            ),
            ProfessionalUser(
                id="usr-farm-pendente",
                nome="Dra. Beatriz Santos (Fictícia)",
                registro_profissional="CRF-DF 9912",
                login="beatriz.pendente",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.FARMACEUTICO,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.PENDENTE_APROVACAO,
                aviso_privacidade_aceito=False,
            ),
            ProfessionalUser(
                id="usr-farm-revogado",
                nome="Dr. Roberto Lima (Fictício)",
                registro_profissional="CRF-DF 3211",
                login="roberto.revogado",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.FARMACEUTICO,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.INATIVA_REVOGADA,
                aviso_privacidade_aceito=False,
            ),
            ProfessionalUser(
                id="usr-auditor-01",
                nome="Ana Costa - Auditora (Fictícia)",
                registro_profissional="MATR-8841",
                login="ana.auditoria",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.AUDITOR_GESTOR,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.ATIVA,
                aviso_privacidade_aceito=True,
                data_aceite_privacidade=datetime.now(timezone.utc),
                versao_privacidade_aceita="v0.2-2026",
            ),
            ProfessionalUser(
                id="usr-resp-clinico",
                nome="Prof. Dr. Eduardo Mendes (Fictício)",
                registro_profissional="CRF-DF 2045",
                login="eduardo.clinico",
                hashed_password=_hash_pass("senha123"),
                perfil=UserRole.RESPONSAVEL_CLINICO,
                unidade="Farmácia Escola Darcy Ribeiro - UnB",
                status_conta=AccountStatus.ATIVA,
                aviso_privacidade_aceito=True,
                data_aceite_privacidade=datetime.now(timezone.utc),
                versao_privacidade_aceita="v0.2-2026",
            ),
        ]

        for user in mock_users:
            self.save_user(user)

    # --- Operações de Usuários ---
    def get_user_by_id(self, user_id: str) -> Optional[ProfessionalUser]:
        with self._lock:
            return self.users.get(user_id)

    def get_user_by_login(self, login: str) -> Optional[ProfessionalUser]:
        with self._lock:
            uid = self.users_by_login.get(login.lower().strip())
            if uid:
                return self.users.get(uid)
            return None

    def save_user(self, user: ProfessionalUser) -> ProfessionalUser:
        with self._lock:
            user.atualizado_em = datetime.now(timezone.utc)
            self.users[user.id] = user
            self.users_by_login[user.login.lower().strip()] = user.id
            return user

    def list_users(self) -> list[ProfessionalUser]:
        with self._lock:
            return list(self.users.values())

    # --- Operações de Sessões ---
    def create_session(self, token: str, user_id: str):
        with self._lock:
            self.sessions[token] = user_id

    def get_session_user(self, token: str) -> Optional[ProfessionalUser]:
        with self._lock:
            user_id = self.sessions.get(token)
            if not user_id:
                return None
            return self.users.get(user_id)

    def revoke_session(self, token: str):
        with self._lock:
            self.sessions.pop(token, None)

    # --- Operações de Atendimentos ---
    def generate_attendance_id(self) -> str:
        with self._lock:
            idx = self._attendance_counter
            self._attendance_counter += 1
            ano = datetime.now(timezone.utc).year
            return f"ATD-{ano}-{idx:05d}"

    def save_attendance(self, attendance: Attendance) -> Attendance:
        with self._lock:
            self.attendances[attendance.id] = attendance
            return attendance

    def get_attendance(self, attendance_id: str) -> Optional[Attendance]:
        with self._lock:
            return self.attendances.get(attendance_id)

    def list_attendances(self, unidade: Optional[str] = None) -> list[Attendance]:
        with self._lock:
            all_atd = list(self.attendances.values())
            if unidade:
                return [a for a in all_atd if a.unidade == unidade]
            return all_atd

    # --- Operações de Auditoria ---
    def add_audit_log(self, log: AuditLog) -> AuditLog:
        with self._lock:
            self.audit_logs.append(log)
            return log

    def list_audit_logs(self, recurso_id: Optional[str] = None, acao: Optional[AuditAction] = None) -> list[AuditLog]:
        with self._lock:
            logs = self.audit_logs
            if recurso_id:
                logs = [l for l in logs if l.recurso_id == recurso_id]
            if acao:
                logs = [l for l in logs if l.acao == acao]
            return list(logs)


# Instância singleton padrão do repositório para a aplicação
repo = Repository()
