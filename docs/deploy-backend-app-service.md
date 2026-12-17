# Backend em Azure App Service

O workflow [Deploy backend](../.github/workflows/deploy-backend.yml) roda na `main`. Ele constrói a imagem do FastAPI, verifica a API e o Alembic com PostgreSQL descartável e publica a imagem testada no GHCR. A Vercel serve o frontend e encaminha `/api/` para a Web App. Use contas e atendimentos fictícios na homologação. [Liberação assistencial](segunda-entrega.md#liberação-assistencial).

## Publicar a primeira imagem

Com o workflow na branch padrão do GitHub, abra **Actions → Deploy backend → Run workflow**, selecione `main` e deixe `deploy_app_service` desmarcado. Copie **Image and tag** do resumo e cole no portal Azure. O CI publica com `GITHUB_TOKEN`. A Web App baixa a imagem privada com um token clássico de uma conta que tenha acesso ao pacote, com escopo `read:packages`. [Autenticação no GHCR](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry#authenticating-to-the-container-registry).

## Configurar a Web App e o banco

1. Crie uma **Web App Linux** com **Container**, suporte a sidecar desligado e **Other container registries**. Use o registro `https://ghcr.io`, a referência publicada e as credenciais de leitura do pacote. Para demonstrações com um banco acessível pela internet, confira a disponibilidade do **F1**. Para alcançar um PostgreSQL privado via integração com VNet, use **Basic B1** ou superior. [Contêiner personalizado](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container) · [Integração com VNet](https://learn.microsoft.com/en-us/azure/app-service/overview-vnet-integration).
2. Configure as variáveis da Web App. Use `WEBSITES_PORT=8000`, `TB_HTTP_LOCAL=0`, `TB_PUBLIC_ORIGIN=https://SEU-FRONT.vercel.app`, `TB_JWT_SECRET`, `TB_POLITICA_PRIVACIDADE` e `DATABASE_URL` com as credenciais de execução da API. Use a conexão TLS do provedor na URL do PostgreSQL. Permita as extensões `vector` e `pg_trgm` no provedor e prepare duas contas de banco, uma para o Alembic alterar o schema e outra com os privilégios de execução da API. [Porta e variáveis no App Service](https://learn.microsoft.com/en-us/azure/app-service/configure-custom-container#configure-port-number).
3. No primeiro deploy e quando o schema mudar, rode o Alembic com a imagem publicada a partir de uma máquina com acesso ao banco. No comando abaixo, o arquivo privado contém `DATABASE_URL` com a conta de migração. Para atualizações, mantenha a compatibilidade do schema com a versão que atende durante a migração.
4. Configure o rewrite da Vercel de `/api/:path*` para `https://HOST-DA-WEB-APP/api/:path*`. Depois do deploy, teste login, renovação de sessão e gravação na URL da Vercel. [Rewrites da Vercel](https://vercel.com/docs/routing/rewrites).

Ative **HTTPS Only** na Web App e defina `TB_AZURE_HTTPS_PROXY=1`. Esse ajuste permite que a API reconheça `X-Forwarded-Proto: https` enviado pelo ingresso do App Service, que termina o TLS antes de encaminhar a requisição ao contêiner. Use o ajuste somente com o ingresso gerenciado da Web App e mantenha `TB_HTTP_LOCAL=0`. [Detecção de HTTPS no App Service](https://learn.microsoft.com/en-us/azure/app-service/containers/how-to-configure-python#detect-https-session).

```bash
docker run --rm --env-file "$ARQUIVO_PRIVADO" "$IMAGEM_PUBLICADA" alembic upgrade head
```

## Automatizar atualizações

1. Crie o Environment `staging-appservice` no GitHub e limite à `main`. Cadastre `AZURE_RESOURCE_GROUP` e `AZURE_WEBAPP_NAME` como variáveis e `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` e `AZURE_SUBSCRIPTION_ID` como secrets. No Microsoft Entra, configure a credencial federada para esse repositório e Environment. Conceda `Website Contributor` à identidade no escopo da Web App. [OIDC no Azure](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-azure) · [Permissões no App Service](https://learn.microsoft.com/en-us/azure/app-service/deploy-github-actions).
2. Depois de aplicar as migrações que a nova versão exigir, execute **Actions → Deploy backend → Run workflow** na `main` com `deploy_app_service` marcado. O job atualiza a imagem por digest e consulta `/health` e `/api/roteiro` no domínio padrão da Web App. [Atualização da imagem pela Azure CLI](https://learn.microsoft.com/en-us/cli/azure/webapp/config/container#az-webapp-config-container-set).
