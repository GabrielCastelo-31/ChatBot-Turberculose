"""
Testes Automatizados para a História de Usuário 2 (HU2 / US-002):
Início do Atendimento Clínico e Roteamento Específico.

Critérios BDD avaliados:
1. Dado que o farmacêutico iniciou um novo atendimento,
   quando selecionar TB ativa ou ILTB e indicar se o tratamento está iniciando,
   em curso ou concluído,
   então o sistema deve abrir o fluxo correspondente, com perguntas e regras
   compatíveis com a situação informada.
2. Identificação interna pseudonimizada do atendimento (RT-01).
3. Auditoria compulsória do início de atendimento (US-048).
4. Isolamento institucional por unidade de atendimento (RT-03).
"""

import pytest
from src.domain.attendance import AttendanceStatus, CareType, StepStatus, TreatmentPhase, TreatmentStatus
from src.domain.audit import AuditAction
from src.domain.user import AccountStatus, ProfessionalUser, UserRole
from src.services.attendance_service import AttendanceService
from src.services.audit_service import AuditService
from src.storage.repository import Repository


@pytest.fixture
def clean_attendance_env():
    repo = Repository()
    auditor = AuditService(repository=repo)
    service = AttendanceService(repository=repo, auditor=auditor)
    farmaceutico = repo.get_user_by_login("mariana.farm")
    return repo, auditor, service, farmaceutico


class TestHU2InicioAtendimento:

    def test_inicio_tb_ativa_iniciando(self, clean_attendance_env):
        """
        Cenário 1: Farmacêutico inicia atendimento de TB ATIVA no status INICIANDO.
        Deve gerar roteiro específico para abertura de caso, acolhimento, análise do RHZE e contatos.
        """
        repo, auditor, service, farm = clean_attendance_env

        atendimento = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.TB_ATIVA,
            status_tratamento=TreatmentStatus.INICIANDO,
            fase_tratamento=TreatmentPhase.INTENSIVA,
            observacoes_iniciais="Primeiro atendimento de dispensação para paciente recém-diagnosticado.",
        )

        # 1. Validações básicas de identificação e integridade
        assert atendimento.id.startswith("ATD-")
        assert atendimento.status == AttendanceStatus.EM_ANDAMENTO
        assert atendimento.tipo_cuidado == CareType.TB_ATIVA
        assert atendimento.status_tratamento == TreatmentStatus.INICIANDO
        assert atendimento.fase_tratamento == TreatmentPhase.INTENSIVA
        assert atendimento.farmaceutico_id == farm.id
        assert atendimento.unidade == farm.unidade

        # 2. Roteiro estruturado dinâmico (7 etapas previstas)
        roteiro = atendimento.roteiro
        assert len(roteiro) >= 5

        titulos = [e.titulo for e in roteiro]
        assert any("Checklist Documental" in t for t in titulos)
        assert any("Dados Clínicos Mínimos" in t for t in titulos)
        assert any("Diagnóstico e Forma Clínica" in t for t in titulos)
        assert any("Análise Técnica da Prescrição" in t for t in titulos)
        assert any("Transmissão e Investigação de Contatos" in t for t in titulos)

        # 3. Perguntas clínicas específicas para TB Ativa Iniciando
        etapa_diag = next(e for e in roteiro if "Diagnóstico" in e.titulo)
        campos_diag = [q.campo for q in etapa_diag.perguntas]
        assert "forma_clinica" in campos_diag
        assert "metodo_diagnostico" in campos_diag
        assert "resistencia_rifampicina" in campos_diag

        # 4. Auditoria de início registrada (US-048)
        logs = auditor.list_logs(acao=AuditAction.ATENDIMENTO_INICIADO)
        assert len(logs) >= 1
        assert logs[-1].recurso_id == atendimento.id
        assert logs[-1].detalhes["tipo_cuidado"] == "TB_ATIVA"
        assert logs[-1].detalhes["status_tratamento"] == "INICIANDO"

    def test_inicio_tb_ativa_em_curso(self, clean_attendance_env):
        """
        Cenário 2: Atendimento de TB ATIVA no status EM CURSO (Acompanhamento).
        Deve focar em tolerabilidade, sinais de alerta de hepatotoxicidade, adesão e transição de fase.
        """
        repo, auditor, service, farm = clean_attendance_env

        atendimento = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.TB_ATIVA,
            status_tratamento=TreatmentStatus.EM_CURSO,
            fase_tratamento=TreatmentPhase.MANUTENCAO,
        )

        roteiro = atendimento.roteiro
        titulos = [e.titulo for e in roteiro]

        # Verifica foco em acompanhamento
        assert any("Acompanhamento Ponderal e Transição de Fase" in t for t in titulos)
        assert any("Avaliação de Adesão e Interrupções" in t for t in titulos)
        assert any("Rastreamento de Reações Adversas e Toxicidade" in t for t in titulos)

        # Checa perguntas de toxicidade hepática (sinais de alarme)
        etapa_reacoes = next(e for e in roteiro if "Reações Adversas" in e.titulo)
        campos_reacoes = [q.campo for q in etapa_reacoes.perguntas]
        assert "reacoes_maiores_alerta" in campos_reacoes
        assert "reacoes_menores" in campos_reacoes

    def test_inicio_tb_ativa_concluido(self, clean_attendance_env):
        """
        Cenário 3: Atendimento de TB ATIVA no status CONCLUÍDO (Alta e encerramento).
        Deve focar em desfecho terapêutico (cura/completo), doses totais e orientações de alta.
        """
        repo, auditor, service, farm = clean_attendance_env

        atendimento = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.TB_ATIVA,
            status_tratamento=TreatmentStatus.CONCLUIDO,
            fase_tratamento=TreatmentPhase.ENCERRAMENTO,
        )

        roteiro = atendimento.roteiro
        titulos = [e.titulo for e in roteiro]

        assert any("Avaliação do Desfecho Terapêutico" in t for t in titulos)
        assert any("Conferência de Doses Totais Cumpridas" in t for t in titulos)
        assert any("Orientações de Alta e Vigilância" in t for t in titulos)

        etapa_desfecho = next(e for e in roteiro if "Desfecho Terapêutico" in e.titulo)
        campos_desfecho = [q.campo for q in etapa_desfecho.perguntas]
        assert "desfecho_clinico" in campos_desfecho

    def test_inicio_iltb_tpt_iniciando(self, clean_attendance_env):
        """
        Cenário 4: Atendimento de ILTB (TPT) Iniciando.
        Critério clínico obrigatório: exclusão de TB ativa antes de iniciar TPT
        e orientação de que ILTB não é transmissível.
        """
        repo, auditor, service, farm = clean_attendance_env

        atendimento = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.ILTB,
            status_tratamento=TreatmentStatus.INICIANDO,
            fase_tratamento=TreatmentPhase.ILTB_3HP,
        )

        assert atendimento.tipo_cuidado == CareType.ILTB
        roteiro = atendimento.roteiro
        titulos = [e.titulo for e in roteiro]

        # Etapas específicas de TPT
        assert any("Indicação do TPT" in t for t in titulos)
        assert any("Exclusão Rigorosa de Tuberculose Ativa" in t for t in titulos)
        assert any("Esquema Profilático Prescrito" in t for t in titulos)
        assert any("Não Transmissão e Adesão" in t for t in titulos)

        # Pergunta de exclusão de tosse / sintomas de doença ativa
        etapa_exclusao = next(e for e in roteiro if "Exclusão Rigorosa" in e.titulo)
        pergunta_sintomas = etapa_exclusao.perguntas[0]
        assert pergunta_sintomas.campo == "sintomas_tb_ativa_presentes"

        # Pergunta sobre esclarecimento de não transmissão da ILTB
        etapa_orient = next(e for e in roteiro if "Não Transmissão" in e.titulo)
        pergunta_nao_transmite = etapa_orient.perguntas[0]
        assert pergunta_nao_transmite.campo == "esclarecido_nao_transmissao"

    def test_inicio_iltb_em_curso_e_concluido(self, clean_attendance_env):
        """Cenário 5: Atendimentos de ILTB em curso e concluído geram seus fluxos específicos."""
        repo, auditor, service, farm = clean_attendance_env

        atd_curso = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.ILTB,
            status_tratamento=TreatmentStatus.EM_CURSO,
        )
        assert any("Monitoramento de Adesão ao TPT" in e.titulo for e in atd_curso.roteiro)

        atd_concluido = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.ILTB,
            status_tratamento=TreatmentStatus.CONCLUIDO,
        )
        assert any("Conclusão do Tratamento Preventivo" in e.titulo for e in atd_concluido.roteiro)

    def test_bloqueio_inicio_atendimento_usuario_sem_acesso(self, clean_attendance_env):
        """Cenário 6: Conta inativa ou sem aceite de privacidade não pode iniciar atendimento."""
        repo, auditor, service, _ = clean_attendance_env

        # 1. Usuário inativo
        user_revogado = repo.get_user_by_login("roberto.revogado")
        with pytest.raises(PermissionError) as exc_info:
            service.start_attendance(
                farmaceutico=user_revogado,
                tipo_cuidado=CareType.TB_ATIVA,
                status_tratamento=TreatmentStatus.INICIANDO,
            )
        assert "Conta inativa ou revogada" in str(exc_info.value)

        # 2. Usuário sem aceite do aviso de privacidade
        user_sem_aceite = repo.get_user_by_login("lucas.novo")
        with pytest.raises(PermissionError) as exc_info2:
            service.start_attendance(
                farmaceutico=user_sem_aceite,
                tipo_cuidado=CareType.TB_ATIVA,
                status_tratamento=TreatmentStatus.INICIANDO,
            )
        assert "Aviso de Privacidade" in str(exc_info2.value)

    def test_isolamento_por_unidade_saude(self, clean_attendance_env):
        """Cenário 7: Profissional não pode acessar atendimento de outra unidade (RT-03)."""
        repo, auditor, service, farm = clean_attendance_env

        atd = service.start_attendance(
            farmaceutico=farm,
            tipo_cuidado=CareType.TB_ATIVA,
            status_tratamento=TreatmentStatus.INICIANDO,
        )

        # Farmacêutico de outra unidade
        outro_farm = ProfessionalUser(
            id="usr-farm-outra-unidade",
            nome="Dr. João (Outra Unidade)",
            registro_profissional="CRF-DF 1111",
            login="joao.outra",
            hashed_password="xxx",
            perfil=UserRole.FARMACEUTICO,
            unidade="UBS 1 Taguatinga Centro",
            status_conta=AccountStatus.ATIVA,
            aviso_privacidade_aceito=True,
        )
        repo.save_user(outro_farm)

        with pytest.raises(PermissionError) as exc:
            service.get_attendance(atd.id, outro_farm)
        assert "outra unidade de saúde" in str(exc.value)

        # Porém, um auditor/gestor pode acessar atendimentos de qualquer unidade para fiscalização
        auditor_user = repo.get_user_by_login("ana.auditoria")
        recuperado_auditor = service.get_attendance(atd.id, auditor_user)
        assert recuperado_auditor.id == atd.id
