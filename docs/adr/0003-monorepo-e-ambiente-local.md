# Monorepo e ambiente local com Docker Compose

O frontend React, a API assistencial em FastAPI e o serviço de RAG serão mantidos no mesmo repositório, em `frontend/`, `backend/` e `rag/`. Cada componente terá dependências e testes próprios. Mudanças nos contratos de API e em seus consumidores poderão ser revisadas juntas.

O Docker Compose orquestrará o ambiente local com os três componentes e PostgreSQL com pgvector. O Makefile na raiz oferecerá `make setup` como ponto de entrada para preparar e iniciar o ambiente de desenvolvimento. O setup deverá poder ser repetido preservando os dados locais.
he
