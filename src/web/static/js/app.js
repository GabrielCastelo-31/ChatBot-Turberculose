/**
 * Lógica do Cliente Web - Assistente de Cuidado Farmacêutico em Tuberculose
 * Implementação das Histórias de Usuário HU1 (US-001) e HU2 (US-002).
 */

let currentUser = null;
let currentToken = null;
let privacyVersion = "v0.2-2026-Novembro";

document.addEventListener("DOMContentLoaded", () => {
  initCareOptions();
  checkAuthSession();

  // Listeners de Formulários
  document.getElementById("form-login").addEventListener("submit", handleLogin);
  document.getElementById("form-novo-atendimento").addEventListener("submit", handleStartAttendance);
  document.getElementById("btn-logout").addEventListener("click", handleLogout);

  // Checkbox de aceite de privacidade
  const checkPrivacy = document.getElementById("check-accept-privacy");
  if (checkPrivacy) {
    checkPrivacy.addEventListener("change", (e) => {
      document.getElementById("btn-accept-privacy").disabled = !e.target.checked;
    });
  }
});

// ══════════════════════════════════════════════════════════════════════
//  HU1 / US-001: AUTENTICAÇÃO E SESSÃO PROFISSIONAL
// ══════════════════════════════════════════════════════════════════════

async function checkAuthSession() {
  try {
    const res = await fetch("/api/auth/me", {
      headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : {},
    });
    if (res.ok) {
      const userData = await res.json();
      onLoginSuccess(userData);
    } else {
      showAuthSection();
    }
  } catch (err) {
    showAuthSection();
  }
}

async function handleLogin(e) {
  e.preventDefault();
  const login = document.getElementById("input-login").value.trim();
  const password = document.getElementById("input-password").value;

  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ login, password }),
    });

    const data = await res.json();

    if (!res.ok) {
      showAlert(data.detail || "Erro ao realizar login.", "danger");
      return;
    }

    currentToken = data.token;
    onLoginSuccess(data.usuario);
  } catch (err) {
    showAlert("Falha de conexão com o servidor.", "danger");
  }
}

function onLoginSuccess(user) {
  currentUser = user;

  // Atualiza barra de perfil no topo
  document.getElementById("user-profile-bar").classList.remove("hidden");
  document.getElementById("user-display-name").textContent = user.nome;
  document.getElementById("user-display-crf").textContent = user.registro_profissional;
  document.getElementById("user-role-badge").textContent = formatRole(user.perfil);
  document.getElementById("user-unit-badge").textContent = user.unidade;

  // Oculta tela de login
  document.getElementById("auth-section").classList.add("hidden");

  // Critério BDD US-001: Verificar se o Aviso de Privacidade foi aceito
  if (!user.aviso_privacidade_aceito) {
    openPrivacyModal();
  } else {
    showWorkspace();
  }
}

async function handleLogout() {
  try {
    await fetch("/api/auth/logout", {
      method: "POST",
      headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : {},
    });
  } catch (e) {}

  currentUser = null;
  currentToken = null;
  document.getElementById("user-profile-bar").classList.add("hidden");
  document.getElementById("app-workspace").classList.add("hidden");
  document.getElementById("auth-section").classList.remove("hidden");
  showAlert("Sessão finalizada com sucesso.", "success");
}

function setDemoCredentials(login, pass) {
  document.getElementById("input-login").value = login;
  document.getElementById("input-password").value = pass;
  document.getElementById("form-login").requestSubmit();
}

function showAuthSection() {
  document.getElementById("auth-section").classList.remove("hidden");
  document.getElementById("app-workspace").classList.add("hidden");
  document.getElementById("user-profile-bar").classList.add("hidden");
}

function showWorkspace() {
  document.getElementById("app-workspace").classList.remove("hidden");
  switchTab("tab-novo");
  onCareSelectionChange();
}

// ══════════════════════════════════════════════════════════════════════
//  AVISO DE PRIVACIDADE INSTITUCIONAL (LGPD / RT-01 / RT-03)
// ══════════════════════════════════════════════════════════════════════

async function openPrivacyModal() {
  try {
    const res = await fetch("/api/auth/privacy-notice");
    const data = await res.json();
    document.getElementById("privacy-modal-content").textContent = data.conteudo;
    document.getElementById("privacy-version-badge").textContent = data.versao;
    privacyVersion = data.versao;

    const modal = document.getElementById("modal-privacy");
    modal.classList.remove("hidden");
  } catch (err) {
    showAlert("Erro ao carregar o aviso de privacidade institucional.", "danger");
  }
}

async function submitPrivacyAcceptance() {
  try {
    const res = await fetch("/api/auth/privacy-notice/accept", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      },
      body: JSON.stringify({ versao: privacyVersion }),
    });

    if (!res.ok) {
      showAlert("Não foi possível registrar o aceite do aviso de privacidade.", "danger");
      return;
    }

    document.getElementById("modal-privacy").classList.add("hidden");
    if (currentUser) currentUser.aviso_privacidade_aceito = true;
    showAlert("Aviso de Privacidade aceito com sucesso. Acesso liberado aos atendimentos.", "success");
    showWorkspace();
  } catch (err) {
    showAlert("Erro de comunicação ao aceitar o termo.", "danger");
  }
}

// ══════════════════════════════════════════════════════════════════════
//  HU2 / US-002: INÍCIO E ROTEAMENTO DINÂMICO DE ATENDIMENTO
// ══════════════════════════════════════════════════════════════════════

function initCareOptions() {
  onCareSelectionChange();
}

function onCareSelectionChange() {
  const careType = document.querySelector('input[name="tipo_cuidado"]:checked')?.value || "TB_ATIVA";
  const treatStatus = document.querySelector('input[name="status_tratamento"]:checked')?.value || "INICIANDO";
  const selectFase = document.getElementById("select-fase-tratamento");

  // Popula o select de fases de acordo com o cuidado
  selectFase.innerHTML = "";
  if (careType === "TB_ATIVA") {
    if (treatStatus === "INICIANDO") {
      selectFase.innerHTML = `
        <option value="INTENSIVA">Fase Intensiva Inicial (2RHZE - 2 meses)</option>
        <option value="OUTRO_ESPECIAL">Esquema Pediátrico / Especial</option>
      `;
    } else if (treatStatus === "EM_CURSO") {
      selectFase.innerHTML = `
        <option value="INTENSIVA">Fase Intensiva (Continuação 1º/2º mês)</option>
        <option value="MANUTENCAO">Fase de Manutenção (4RH - 3º ao 6º mês)</option>
      `;
    } else {
      selectFase.innerHTML = `
        <option value="ENCERRAMENTO">Encerramento Terapêutico (6º mês)</option>
      `;
    }
  } else {
    // ILTB
    selectFase.innerHTML = `
      <option value="ILTB_3HP">Esquema 3HP (Rifapentina + Isoniazida semanal - 12 doses)</option>
      <option value="ILTB_1HP">Esquema 1HP (Rifapentina + Isoniazida diário - 28 doses)</option>
      <option value="ILTB_6H">Esquema 6H (Isoniazida diária - 180 doses)</option>
      <option value="ILTB_4R">Esquema 4R (Rifampicina diária - 120 doses)</option>
    `;
  }

  // Atualiza pré-visualização dinâmica das etapas
  fetchWorkflowPreview(careType, treatStatus, selectFase.value);
}

async function fetchWorkflowPreview(tipoCuidado, statusTratamento, faseTratamento) {
  try {
    const res = await fetch("/api/attendances/preview-workflow", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      },
      body: JSON.stringify({
        tipo_cuidado: tipoCuidado,
        status_tratamento: statusTratamento,
        fase_tratamento: faseTratamento,
      }),
    });

    if (res.ok) {
      const steps = await res.json();
      renderWorkflowPreview(steps);
    }
  } catch (e) {}
}

function renderWorkflowPreview(steps) {
  const container = document.getElementById("preview-steps-list");
  document.getElementById("preview-badge").textContent = `${steps.length} etapas geradas`;
  container.innerHTML = "";

  steps.forEach((step) => {
    const div = document.createElement("div");
    div.className = "step-preview-item";
    div.innerHTML = `
      <div class="step-preview-left">
        <span class="step-order-badge">${step.ordem}</span>
        <div>
          <strong>${escapeHtml(step.titulo)}</strong>
          <p class="small text-muted">${escapeHtml(step.descricao)}</p>
        </div>
      </div>
      <div>
        <span class="badge badge-neutral">${escapeHtml(step.us_relacionada)}</span>
      </div>
    `;
    container.appendChild(div);
  });
}

async function handleStartAttendance(e) {
  e.preventDefault();

  const tipo_cuidado = document.querySelector('input[name="tipo_cuidado"]:checked').value;
  const status_tratamento = document.querySelector('input[name="status_tratamento"]:checked').value;
  const fase_tratamento = document.getElementById("select-fase-tratamento").value;
  const observacoes_iniciais = document.getElementById("input-obs-iniciais").value.trim() || null;

  try {
    const res = await fetch("/api/attendances", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      },
      body: JSON.stringify({
        tipo_cuidado,
        status_tratamento,
        fase_tratamento,
        observacoes_iniciais,
      }),
    });

    const data = await res.json();

    if (!res.ok) {
      showAlert(data.detail || "Falha ao iniciar atendimento.", "danger");
      return;
    }

    showAlert(`Atendimento ${data.id} iniciado com sucesso! Fluxo clínico estruturado.`, "success");
    renderActiveAttendance(data);
  } catch (err) {
    showAlert("Erro de conexão ao iniciar atendimento.", "danger");
  }
}

function renderActiveAttendance(atd) {
  const container = document.getElementById("active-attendance-container");
  container.classList.remove("hidden");

  document.getElementById("active-atd-id").textContent = atd.id;
  document.getElementById("active-atd-summary").textContent = `${formatCare(atd.tipo_cuidado)} • ${formatStatus(atd.status_tratamento)} • ${atd.fase_tratamento || "Padrão"}`;
  document.getElementById("active-atd-unit").textContent = atd.unidade;
  document.getElementById("active-atd-farm").textContent = atd.farmaceutico_nome;

  const stepsAccordion = document.getElementById("active-workflow-steps");
  stepsAccordion.innerHTML = "";

  atd.roteiro.forEach((step) => {
    const card = document.createElement("div");
    card.className = "workflow-step-card";

    let questionsHtml = "";
    if (step.perguntas && step.perguntas.length > 0) {
      questionsHtml = step.perguntas
        .map(
          (q) => `
        <div class="question-item">
          <p class="question-enunciado">${escapeHtml(q.enunciado)}</p>
          ${renderQuestionInput(q)}
          ${q.dica ? `<p class="question-dica">💡 ${escapeHtml(q.dica)}</p>` : ""}
        </div>
      `
        )
        .join("");
    } else {
      questionsHtml = `<p class="small text-muted">Nenhuma pergunta cadastrada para esta etapa.</p>`;
    }

    card.innerHTML = `
      <div class="workflow-step-header">
        <h4><span class="step-order-badge">${step.ordem}</span> ${escapeHtml(step.titulo)}</h4>
        <span class="badge badge-primary">${escapeHtml(step.us_relacionada)}</span>
      </div>
      <div class="workflow-step-body">
        <p class="small text-muted mb-2">${escapeHtml(step.descricao)}</p>
        <div class="questions-list">${questionsHtml}</div>
      </div>
    `;

    stepsAccordion.appendChild(card);
  });

  // Rola até o atendimento ativo com foco
  container.scrollIntoView({ behavior: "smooth" });
}

function renderQuestionInput(q) {
  if (q.tipo_resposta === "radio") {
    return `
      <div class="question-options-group">
        ${q.opcoes
          .map(
            (op, i) => `
          <label class="radio-label">
            <input type="radio" name="${q.id}" value="${escapeHtml(op)}" ${i === 0 ? "checked" : ""}>
            <span>${escapeHtml(op)}</span>
          </label>
        `
          )
          .join("")}
      </div>
    `;
  } else if (q.tipo_resposta === "select") {
    return `
      <select class="form-control" name="${q.id}">
        ${q.opcoes.map((op) => `<option value="${escapeHtml(op)}">${escapeHtml(op)}</option>`).join("")}
      </select>
    `;
  } else if (q.tipo_resposta === "checkbox") {
    return `
      <div class="question-options-group">
        ${q.opcoes
          .map(
            (op) => `
          <label class="checkbox-label">
            <input type="checkbox" name="${q.id}" value="${escapeHtml(op)}">
            <span>${escapeHtml(op)}</span>
          </label>
        `
          )
          .join("")}
      </div>
    `;
  } else if (q.tipo_resposta === "number") {
    return `<input type="number" step="any" class="form-control" name="${q.id}" placeholder="Informe o valor numérico">`;
  } else {
    return `<input type="text" class="form-control" name="${q.id}" placeholder="Resposta descritiva">`;
  }
}

// ══════════════════════════════════════════════════════════════════════
//  LISTAGEM DE ATENDIMENTOS (TAB 2)
// ══════════════════════════════════════════════════════════════════════

async function loadAttendancesList() {
  const tbody = document.getElementById("attendances-table-body");
  tbody.innerHTML = `<tr><td colspan="7" class="text-center">Carregando atendimentos...</td></tr>`;

  try {
    const res = await fetch("/api/attendances", {
      headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : {},
    });

    if (!res.ok) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-danger">Falha ao carregar atendimentos.</td></tr>`;
      return;
    }

    const attendances = await res.json();
    if (attendances.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" class="text-center text-muted">Nenhum atendimento iniciado nesta unidade ainda.</td></tr>`;
      return;
    }

    tbody.innerHTML = attendances
      .map(
        (a) => `
      <tr>
        <td><strong>${escapeHtml(a.id)}</strong></td>
        <td>${formatDate(a.data_inicio)}</td>
        <td><span class="badge ${a.tipo_cuidado === "TB_ATIVA" ? "badge-warning" : "badge-info"}">${formatCare(a.tipo_cuidado)}</span></td>
        <td><span class="badge badge-success">${formatStatus(a.status_tratamento)}</span></td>
        <td>${escapeHtml(a.farmaceutico_nome)}</td>
        <td>${a.roteiro.length} etapas</td>
        <td>
          <button class="btn btn-outline btn-sm" onclick='viewAttendanceDetails(${JSON.stringify(a)})'>Visualizar</button>
        </td>
      </tr>
    `
      )
      .join("");
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" class="text-center text-danger">Erro de rede.</td></tr>`;
  }
}

function viewAttendanceDetails(atd) {
  switchTab("tab-novo");
  renderActiveAttendance(atd);
}

// ══════════════════════════════════════════════════════════════════════
//  GOVERNANÇA E AUDITORIA (TAB 3 - US-001 / US-048)
// ══════════════════════════════════════════════════════════════════════

async function loadGovernanceData() {
  await loadUsersList();
  await loadAuditLogs();
}

async function loadUsersList() {
  const tbody = document.getElementById("users-table-body");
  tbody.innerHTML = `<tr><td colspan="6" class="text-center">Carregando usuários...</td></tr>`;

  try {
    const res = await fetch("/api/auth/users", {
      headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : {},
    });

    if (!res.ok) return;
    const users = await res.json();

    tbody.innerHTML = users
      .map((u) => {
        let badgeClass = "badge-success";
        if (u.status_conta === "pendente_aprovacao") badgeClass = "badge-warning";
        if (u.status_conta === "inativa_revogada") badgeClass = "badge-danger";

        const isRevoked = u.status_conta === "inativa_revogada";

        return `
        <tr>
          <td><strong>${escapeHtml(u.nome)}</strong><br><small class="text-muted">${escapeHtml(u.login)}</small></td>
          <td>${escapeHtml(u.registro_profissional)}</td>
          <td>${formatRole(u.perfil)}</td>
          <td><span class="badge ${badgeClass}">${escapeHtml(u.status_conta)}</span></td>
          <td>${u.aviso_privacidade_aceito ? "✅ Sim" : "❌ Não"}</td>
          <td>
            ${
              isRevoked
                ? `<button class="btn btn-secondary btn-sm" onclick="enableUserAccount('${u.id}', '${escapeHtml(u.nome)}')">Habilitar</button>`
                : `<button class="btn btn-outline btn-sm" onclick="revokeUserAccount('${u.id}', '${escapeHtml(u.nome)}')">Revogar</button>`
            }
          </td>
        </tr>
      `;
      })
      .join("");
  } catch (err) {}
}

async function revokeUserAccount(userId, name) {
  const motivo = prompt(`Informe o motivo auditável para revogar o acesso de ${name}:`, "Inativação por término de contrato / redistribuição");
  if (!motivo) return;

  try {
    const res = await fetch(`/api/auth/users/${userId}/revoke`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      },
      body: JSON.stringify({ motivo }),
    });

    const data = await res.json();
    if (!res.ok) {
      showAlert(data.detail || "Erro ao revogar conta.", "danger");
      return;
    }
    showAlert(data.mensagem, "warning");
    loadGovernanceData();
  } catch (e) {
    showAlert("Falha ao revogar conta.", "danger");
  }
}

async function enableUserAccount(userId, name) {
  const motivo = prompt(`Informe o motivo auditável para habilitar o acesso de ${name}:`, "Aprovação institucional do cadastro e perfil");
  if (!motivo) return;

  try {
    const res = await fetch(`/api/auth/users/${userId}/enable`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(currentToken ? { Authorization: `Bearer ${currentToken}` } : {}),
      },
      body: JSON.stringify({ motivo }),
    });

    const data = await res.json();
    if (!res.ok) {
      showAlert(data.detail || "Erro ao habilitar conta.", "danger");
      return;
    }
    showAlert(data.mensagem, "success");
    loadGovernanceData();
  } catch (e) {
    showAlert("Falha ao habilitar conta.", "danger");
  }
}

async function loadAuditLogs() {
  const tbody = document.getElementById("audit-table-body");
  tbody.innerHTML = `<tr><td colspan="6" class="text-center">Carregando logs de auditoria...</td></tr>`;

  try {
    const res = await fetch("/api/audit/logs", {
      headers: currentToken ? { Authorization: `Bearer ${currentToken}` } : {},
    });

    if (!res.ok) return;
    const logs = await res.json();

    if (logs.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" class="text-center text-muted">Nenhum evento registrado ainda.</td></tr>`;
      return;
    }

    // Mostra os logs mais recentes primeiro
    const reversed = [...logs].reverse();

    tbody.innerHTML = reversed
      .map(
        (l) => `
      <tr>
        <td><small>${formatDate(l.timestamp)}</small></td>
        <td><span class="badge ${getAuditBadgeClass(l.acao)}">${escapeHtml(l.acao)}</span></td>
        <td><strong>${escapeHtml(l.ator_nome)}</strong><br><small class="text-muted">${escapeHtml(l.ator_perfil)}</small></td>
        <td>${escapeHtml(l.unidade)}</td>
        <td>${escapeHtml(l.recurso_tipo)}: <code>${escapeHtml(l.recurso_id)}</code></td>
        <td><pre class="small" style="font-size:0.75rem">${escapeHtml(JSON.stringify(l.detalhes))}</pre></td>
      </tr>
    `
      )
      .join("");
  } catch (err) {}
}

// ══════════════════════════════════════════════════════════════════════
//  HELPERS E UTILITÁRIOS
// ══════════════════════════════════════════════════════════════════════

function switchTab(tabId) {
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll(".tab-button").forEach((b) => {
    b.classList.remove("active");
    b.setAttribute("aria-selected", "false");
  });

  const activePanel = document.getElementById(tabId);
  if (activePanel) activePanel.classList.add("active");

  const activeBtn = document.querySelector(`[aria-controls="${tabId}"]`);
  if (activeBtn) {
    activeBtn.classList.add("active");
    activeBtn.setAttribute("aria-selected", "true");
  }

  if (tabId === "tab-lista") {
    loadAttendancesList();
  } else if (tabId === "tab-gestao") {
    loadGovernanceData();
  }
}

function showAlert(message, type = "info") {
  const container = document.getElementById("system-alert-container");
  const alertDiv = document.createElement("div");
  alertDiv.className = `alert alert-${type}`;
  alertDiv.innerHTML = `
    <span>${escapeHtml(message)}</span>
    <button type="button" class="btn btn-sm btn-secondary" onclick="this.parentElement.remove()" aria-label="Fechar alerta">✕</button>
  `;
  container.appendChild(alertDiv);

  setTimeout(() => {
    alertDiv.remove();
  }, 6000);
}

function formatRole(role) {
  if (role === "farmaceutico") return "Farmacêutico";
  if (role === "responsavel_clinico") return "Responsável Clínico";
  if (role === "auditor_gestor") return "Auditor / Gestor";
  return role;
}

function formatCare(care) {
  return care === "TB_ATIVA" ? "TB Ativa" : "ILTB (TPT)";
}

function formatStatus(status) {
  if (status === "INICIANDO") return "Iniciando";
  if (status === "EM_CURSO") return "Em Curso";
  if (status === "CONCLUIDO") return "Concluído";
  return status;
}

function formatDate(isoStr) {
  if (!isoStr) return "-";
  const d = new Date(isoStr);
  return d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "medium" });
}

function getAuditBadgeClass(acao) {
  if (acao.includes("SUCESSO") || acao.includes("HABILITADA")) return "badge-success";
  if (acao.includes("FALHA") || acao.includes("REVOGADA") || acao.includes("NEGADO")) return "badge-danger";
  if (acao.includes("INICIADO")) return "badge-primary";
  return "badge-neutral";
}

function escapeHtml(str) {
  if (!str) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}
