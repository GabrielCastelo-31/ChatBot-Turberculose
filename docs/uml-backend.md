# Diagrama de Classes UML — Backend

Visão estrutural das classes, portas `ABC` (interfaces explícitas) e adaptadores do backend na arquitetura hexagonal. O bloco Mermaid abaixo pode ser visualizado diretamente no GitHub ou importado em ferramentas externas (como [Mermaid Live Editor](https://mermaid.live/) e Mermaid Chart).

## Mapeamento de camadas

| Namespace no diagrama | Pacote Python | Papel arquitetural |
| --- | --- | --- |
| `Routers_HTTP` | `backend/routers/` | Adaptadores de entrada HTTP (`APIRouter` FastAPI) |
| `Application` | `backend/application/` | Casos de uso (`Atendimento`, `AccessService`), `Decorator` (`CachedRoteiroCatalog`) e portas `ABC` (`ports.py`) |
| `Domain_Clinico` | `backend/domain/` e `backend/domain/diseases/` | Regras clínicas puras (`Strategy`, `State`, `Composite`) |
| `Domain_Acesso` | `backend/domain/access.py` | Entidades, Value Objects e regras puras de acesso (sem `pwdlib` ou `os.getenv`) |
| `Adapters_Infraestrutura` | `backend/adapters/` | Implementações concretas que herdam explicitamente as portas `ABC` (`PostgreSQL`, `AuthX`, `Argon2id`, `CMED`) |

## Diagrama de classes

```mermaid
classDiagram
    direction TB

    namespace Routers_HTTP {
        class AuthRouter {
            <<APIRouter /api/auth>>
            +login(Credentials)
            +register(Registration)
            +refresh()
            +logout()
            +me()
            +acknowledge(Acknowledgment)
        }
        class AtendimentosRouter {
            <<APIRouter /api/atendimentos>>
            +list()
            +create(Opening)
            +get(id)
            +stage_context(id, step)
            +update(id, Patch)
            +correct(id, Correction)
            +corrections(id)
        }
        class AdminRouter {
            <<APIRouter /api/admin>>
            +list_accounts()
            +review_account(id, Review)
        }
        class CatalogoRouter {
            <<APIRouter /api>>
            +opening_options(doenca)
            +roteiro_by_code(codigo)
            +cmed_search(q)
        }
    }

    namespace Application {
        class Atendimento {
            <<Facade / UseCase>>
            +opening_options(doenca) dict
            +stage_context(key, step) dict
            +list() list~dict~
            +create(payload, request_id) dict
            +get(key) dict
            +update(key, payload, request_id) dict
            +correct(key, step, payload, expected, request_id) dict
            +corrections(key) list~dict~
        }
        class AccessService {
            <<UseCase>>
            +units() list~dict~
            +register(login, password, unit, policy_version) void
            +login(login, password) tuple
            +session(access_token) Professional
            +refresh(refresh_token) tuple
            +logout(access_token, refresh_token) void
            +acknowledge(actor, version) void
            +accounts(actor) list~dict~
            +review(actor, target_id, action, role) void
            +bootstrap(login, password, unit) Professional
        }
        class WriteRequest {
            <<ValueObject>>
            +id: UUID
            +signature: str
            +from_payload(key, payload)$ WriteRequest
        }
        class Repository {
            <<ABC / Port>>
            +create(record, request_id)* dict
            +get(key)* dict
            +list()* list~dict~
            +change(key, apply, request_id)* dict
            +corrections(key)* list~dict~
        }
        class RoteiroCatalog {
            <<ABC / Port>>
            +get(roteiro_id)* RoteiroSpec
            +get_vigente(doenca_codigo)* RoteiroSpec
        }
        class CmedCatalog {
            <<ABC / Port>>
            +search(phrase)* dict
            +resolve_term(phrase)* dict
        }
        class AccessRepository {
            <<ABC / Port>>
            +list_units()* list~dict~
            +create_account(profile, senha_hash)* bool
            +get_credentials(login)* AccountCredentials
            +complete_login(account_id, session_id, refresh_jti, now, expires_at)* tuple
            +get_session_account(session_id, account_id, now)* Professional
            +rotate_session(session_id, account_id, expected_jti, new_jti, now)* Professional
            +delete_session(session_id)* void
            +list_accounts(actor)* list~dict~
            +apply_account_review(actor, target_id, decide)* void
        }
        class PasswordHasher {
            <<ABC / Port>>
            +hash(password)* str
            +verify(password, stored)* bool
            +dummy_verify(password)* void
        }
        class TokenProvider {
            <<ABC / Port>>
            +issue_tokens(account_id, session_id)* SessionTokens
            +verify_access_token(token)* TokenClaims
            +verify_refresh_token(token)* TokenClaims
            +extract_session_id(access_token, refresh_token)* UUID
        }
        class CachedRoteiroCatalog {
            <<Decorator>>
            +get(roteiro_id) RoteiroSpec
            +get_vigente(doenca_codigo) RoteiroSpec
        }
    }

    namespace Domain_Clinico {
        class RoteiroSpec {
            <<Entity>>
            +id: str
            +doenca_codigo: str
            +versao: int
            +motor: str
            +status: str
            +percursos: tuple~str~
            +esquemas: dict
            +diagnostico: dict
            +concomitantes: dict
            +initial_step() str
            +opening_regimens() dict
            +metadata_payload() dict
            +from_record(row, etapas_rows)$ RoteiroSpec
        }
        class EtapaSpec {
            <<ValueObject>>
            +codigo: str
            +rotulo: str
            +campos: tuple~str~
            +permite_rag: bool
            +descricao: str
            +to_payload() dict
        }
        class StepState {
            <<State>>
            +fields() list~str~
            +next_step() str
            +allowed_actions() list~str~
            +validate_transition(change, target_step) void
        }
        class RoteiroStrategy {
            <<ABC / Strategy>>
            +spec: RoteiroSpec
            +describe(record, step)* dict
            +normalize_field(field, value, merged)* any
            +validate(before, change, after)* void
            +validate_correction(before, step, change, after)* void
            +evaluate(record)* list~Achado~
            +review(record)* dict
        }
        class DeclarativeStrategy {
            +spec: RoteiroSpec
            +describe(record, step) dict
            +normalize_field(field, value, merged) any
            +validate(before, change, after) void
            +validate_correction(before, step, change, after) void
            +evaluate(record) list~Achado~
            +review(record) dict
        }
        class TuberculosisStrategy {
            +normalize_field(field, value, merged) any
            +describe(record, step) dict
        }
        class Achado {
            <<ValueObject>>
            +regra_id: str
            +tipo: str
            +mensagem: str
            +fonte: str
        }
        class RegraClinica {
            <<ABC / Composite>>
            +avaliar(record)* list~Achado~
        }
        class GrupoDeRegras {
            <<Composite>>
            +avaliar(record) list~Achado~
        }
        class RegraDadosAntropometricos {
            +avaliar(record) list~Achado~
        }
        class RegraChecklistDocumentos {
            +avaliar(record) list~Achado~
        }
        class RegraCabecalhoPrescricao {
            +avaliar(record) list~Achado~
        }
        class RegraItensMedicamentos {
            +avaliar(record) list~Achado~
        }
        class RegraValidadePrescricao {
            +avaliar(record) list~Achado~
        }
        class RegraConcomitantes {
            +avaliar(record) list~Achado~
        }
        class RegraLimitacoesConfiguradas {
            +avaliar(record) list~Achado~
        }
        class RegraDiagnosticoTB {
            +avaliar(record) list~Achado~
        }
    }

    namespace Domain_Acesso {
        class Professional {
            <<Entity>>
            +id: UUID
            +login: str
            +unidade_id: str
            +papel: str
            +estado: str
            +politica_lida: str
        }
        class AccountCredentials {
            <<ValueObject>>
            +senha_hash: str
            +falhas: int
            +bloqueado_ate: datetime
        }
        class SessionTokens {
            <<ValueObject>>
            +access_token: str
            +refresh_token: str
            +refresh_jti: str
            +expires_at: datetime
        }
        class TokenClaims {
            <<ValueObject>>
            +account_id: UUID
            +session_id: UUID
            +jti: str
        }
        class PrivacyPolicy {
            <<ValueObject>>
            +versao: str
            +aviso: str
            +canal: str
        }
    }

    namespace Adapters_Infraestrutura {
        class PostgresRepository {
            +create(record, request_id) dict
            +list() list~dict~
            +get(key) dict
            +corrections(key) list~dict~
            +change(key, apply, request_id) dict
        }
        class PostgresRoteiroCatalog {
            +get(roteiro_id) RoteiroSpec
            +get_vigente(doenca_codigo) RoteiroSpec
        }
        class PostgresAccessRepository {
            +list_units() list~dict~
            +create_account(profile, senha_hash) bool
            +get_credentials(login) AccountCredentials
            +complete_login(account_id, session_id, refresh_jti, now, expires_at) tuple
            +rotate_session(session_id, account_id, expected_jti, new_jti, now) Professional
            +list_accounts(actor) list~dict~
            +apply_account_review(actor, target_id, decide) void
        }
        class AuthXTokenProvider {
            +issue_tokens(account_id, session_id) SessionTokens
            +verify_access_token(token) TokenClaims
            +verify_refresh_token(token) TokenClaims
            +set_cookies(response, tokens) void
            +unset_cookies(response) void
        }
        class Argon2PasswordHasher {
            +hash(password) str
            +verify(password, stored) bool
            +dummy_verify(password) void
        }
        class PostgresCmedCatalog {
            +search(phrase) dict
            +resolve_term(phrase) dict
        }
    }

    %% Routers -> Application / Ports
    AtendimentosRouter --> Atendimento : delega
    AuthRouter --> AccessService : delega
    AuthRouter --> AuthXTokenProvider : cookies
    AdminRouter --> AccessService : delega
    CatalogoRouter --> RoteiroCatalog : metadados
    CatalogoRouter --> CmedCatalog : busca CMED

    %% Application -> Ports & Domain
    Atendimento --> Repository : persiste via porta
    Atendimento --> RoteiroCatalog : carrega roteiro
    Atendimento --> CmedCatalog : resolve concomitantes
    Atendimento --> RoteiroStrategy : aplica regras
    Atendimento ..> WriteRequest : idempotência

    AccessService --> AccessRepository : porta
    AccessService --> PasswordHasher : porta
    AccessService --> TokenProvider : porta
    AccessService --> PrivacyPolicy : versão vigente

    %% Explicit ABC implementations (extends / implements)
    RoteiroCatalog <|-- PostgresRoteiroCatalog
    RoteiroCatalog <|-- CachedRoteiroCatalog
    CachedRoteiroCatalog o-- RoteiroCatalog : envolve
    RoteiroCatalog ..> RoteiroSpec : retorna

    Repository <|-- PostgresRepository
    AccessRepository <|-- PostgresAccessRepository
    CmedCatalog <|-- PostgresCmedCatalog
    PasswordHasher <|-- Argon2PasswordHasher
    TokenProvider <|-- AuthXTokenProvider

    %% Domain Clinico: Strategy, State, Composite
    RoteiroSpec *-- EtapaSpec : etapas
    RoteiroStrategy <|-- DeclarativeStrategy
    DeclarativeStrategy <|-- TuberculosisStrategy
    DeclarativeStrategy --> RoteiroSpec : usa
    DeclarativeStrategy --> StepState : transições
    DeclarativeStrategy *-- GrupoDeRegras : avalia
    TuberculosisStrategy --> RegraDiagnosticoTB : adiciona regra TB

    RegraClinica <|-- GrupoDeRegras
    GrupoDeRegras o-- RegraClinica : compõe
    RegraClinica <|-- RegraDadosAntropometricos
    RegraClinica <|-- RegraChecklistDocumentos
    RegraClinica <|-- RegraCabecalhoPrescricao
    RegraClinica <|-- RegraItensMedicamentos
    RegraClinica <|-- RegraValidadePrescricao
    RegraClinica <|-- RegraConcomitantes
    RegraClinica <|-- RegraLimitacoesConfiguradas
    RegraClinica <|-- RegraDiagnosticoTB
    RegraClinica ..> Achado : produz

    %% Domain Acesso
    AccountCredentials *-- Professional : profile
    TokenProvider ..> SessionTokens : emite
    TokenProvider ..> TokenClaims : valida
```
