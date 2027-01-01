# web-ai-angular-aql-docs

![Angular 22](https://img.shields.io/badge/Angular-22-DD0031?style=for-the-badge&logo=angular&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![Material UI](https://img.shields.io/badge/Material%20UI-007FFF?style=for-the-badge&logo=mui&logoColor=white)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Node.js 22](https://img.shields.io/badge/Node.js-22-5FA04E?style=for-the-badge&logo=nodedotjs&logoColor=white)
![PostgreSQL 18](https://img.shields.io/badge/PostgreSQL-18-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis 8](https://img.shields.io/badge/Redis-8-FF4438?style=for-the-badge&logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![LLM](https://img.shields.io/badge/LLM-412991?style=for-the-badge&logo=openai&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-000000?style=for-the-badge&logo=modelcontextprotocol&logoColor=white)
![RAG](https://img.shields.io/badge/RAG-0A66C2?style=for-the-badge&logo=databricks&logoColor=white)
![OpenLDAP](https://img.shields.io/badge/OpenLDAP-0A7E8C?style=for-the-badge&logo=openldap&logoColor=white)
![Keycloak](https://img.shields.io/badge/Keycloak-4D4D4D?style=for-the-badge&logo=keycloak&logoColor=white)

## Description
A secured api/frontend for the AQL platform.
Features
- Getting-Started
- Query-Language
- Examples
- Sources
- Script
- LLM RAG over aql docs
  - Store answers in Redis as cache
  - Uses OAuth
    - Secured MCP
    - Secured Database with user proxy
    - Integrate Open LDAP to federate identity provider

---

## Users / Passwords

| ID | Password | Permission |
|---------|---------|--------|
| admin | admin | read / write |
| dev | dev | write |
| guest | guest | read |
| test | test | read / write |
| prod | prod | read |

Admin gets it own landing page.

Guest gets everything but Ask page.

---

## Versioning

| Version | Request | Result |
|---------|---------|--------|
| **1.x – LangGraph & Ollama** | | |
| 1.0 | Harden LangGraph: Redis, retries, fallback, recovery, parallel agents | Built, with a recursion limit of 3 |
| 1.1 | How to pull `llama3.2:1b` | Gave the command |
| 1.2 | Pull it from Compose | Added a one-shot `ollama-pull` service |
| **2.x – MCP & OAuth** | | |
| 2.0 | MCP with OAuth 2.1, PKCE and `tickets:read` | Added Keycloak and token checks |
| 2.1 | Run the token test from Compose | Added the `mcp-test` runner |
| 2.2 | Password from a Docker secret | Done |
| **3.x – Postgres audit, history & login** | | |
| 3.0 | Postgres audit trail, history table, two doc-page bugs | Built, with Keycloak web login |
| 3.1 | Combine certificate setup and Postgres | Multistage Dockerfile |
| 3.2 | Drop the user | Removed from the table and history |
| 3.3 | Keep at most 10 entries | Oldest rows are deleted |
| 3.4 | Remove the login | Web login removed; MCP still protected |
| 3.5 | Rebundle and repost install steps | Full zip and instructions |
| 3.6 | Postgres certificate permission error | Fixed the Dockerfile |
| **4.x – Graders, citations & chunks** | | |
| 4.0 | Add document grader, hallucination check, quoted citations (limit 10) | Implemented |
| 4.1 | Persist chunks until documents change | Change detection added |
| 4.2 | Save chunks in Postgres | `doc_chunks` table |
| 4.3 | FastAPI can't find the certificate | Explained volume mounts to check |
| 4.4 | Running out of resources | Recommended lighter Ollama settings |
| **5.x – Refactor & history UI** | | |
| 5.0 | Refactor into `ai/`, `database/`, `routers/` | Done |
| 5.1 | Clear button that truncates history | Added |
| 5.2 | Hide rows instead of deleting | `visible` column |
| 5.3 | History doesn't clear | Fixed the BFF DELETE route |
| **6.x – Auth foundation & frontend** | | |
| 6.0 | Auth foundation | Removed API key from FastAPI + Node; use JWT from Keycloak<br>Added `login.*` to frontend as default |
| 6.1 | Keycloak login | Replaced demo login with real Keycloak auth |
| 6.2 | Settings + logout | Logout button on a Settings nav item<br>Settings opens a modal showing username |
| 6.3 | Ask page + nav order | Moved speech-textbox + search history to Ask page<br>Nav: Ask before Settings; Settings last |
| 6.4 | Fixes (auth / UI) | Added missing auth import<br>Carousel buttons → arrows; mic → microphone icon<br>Fixed 500 when clearing search history |
| 6.5 | Guest access | Guest user in Keycloak with `docs:read`<br>“Login as Guest” on login page<br>Hide Ask from navbar for guests |
| 6.6 | Admin + landing + history | Admin user with read/write scopes<br>After login, land on Ask (guest → home)<br>History shows all entries (visible + hidden) |
| **7.x – Postgres hardening** | | |
| 7.0 | Postgres image | Confirmed no Postgres Dockerfile was provided; user supplied `Dockerfile-4` (Postgres TLS) |
| 7.1 | Postgres 18 + TLS + OAuth-ready | Postgres 18<br>Self-signed SSL for Keycloak<br>Adjusted Postgres cert SANs for FastAPI / Keycloak<br>Postgres accepts OAuth from FastAPI (HBA + fallback password) |
| **8.x – Per-user history & RLS** | | |
| 8.0 | Per-user search history | `username` column on search history<br>Record current OAuth user on ask<br>Admin sees all; others only their own |
| 8.1 | Row Level Security | RLS on `search_audit` via `app.username` / `app.is_admin` session settings |
| **9.x – Settings & sessions** | | |
| 9.0 | Settings modal fields | Under username: Keycloak scope<br>Last login (or “Never”) |
| 9.1 | Sessions + admin messaging (WebSockets) | Postgres table for login times<br>Admin-only “Logged in”: message all / one user / end sessions<br>WebSockets for live notify + force logout |
| **10.x – Users & LDAP** | | |
| 10.0 | Keycloak users | `test` → read + write<br>`prod` → read only |
| 10.1 | OpenLDAP | Image `osixia/openldap:1.5.0`<br>Self-signed LDAP SSL<br>Keycloak user federation from OpenLDAP |

---

## Screenshots

![Home](https://bearddaniel80-netizen.github.io/web-assets-lib/aql-docs/angular_docs_00.png)
![Quick Start](https://bearddaniel80-netizen.github.io/web-assets-lib/aql-docs/angular_docs_01.png)
![Samples](https://bearddaniel80-netizen.github.io/web-assets-lib/aql-docs/angular_docs_02.png)

---

## Dependencies

- [Aegis Link](https://github.com/bearddaniel80-netizen/aegis-link.git)
- [Angular Component Library](https://github.com/bearddaniel80-netizen/typescript-angular-lib.git)
- [AQL Public](https://github.com/bearddaniel80-netizen/aql-public.git)

---

## Endpoints
These endpoint can also be reached with 
```bash
curl -ikL localhost
```
while services are running.

### /api/examples/list
Displays all possible files in examples directory.

### /api/examples/{filename}
Shows individual files

### /api/scripts/list
Displays all possible files in scripts directory.

### /api/scripts/{filename}
Shows individual files

### /api/sources/list
Displays all possible files in sources directory.

### /api/sources/{filename}
Shows individual files

### /api/{filenames}
Shows `getting-started` and `query-langage` files.

### /api/rag/ask
Lets users ask AI about AQL based on documentation.

### /api/rag/history
- GET fetch and filters based user id.
- DELETE hides and updates `visible` field on audit table

### /api/rag/status
Lets app know when chunking is complete

---

## To run

### Kubernetes

```bash
# copy your real files over the placeholders first
cp ./minio/init-minio.sh stack/files/init-minio.sh
cp ./minio/policy.json   stack/files/policy.json

helm install myapp ./stack \
  --set minio.bucket=YOUR_BUCKET \
  --set secrets.fastapiInternalKey=... \
  --set secrets.minioAppUser=... --set secrets.minioAppPassword=... \
  --set secrets.minioRootUser=... --set secrets.minioRootPassword=...
```

### Start services
```bash
docker compose up --build
```

### View frontend
[localhost](https://localhost)

### Health check
```bash
curl -ikL localhost/health
```

### Call API
```bash
curl -ikL localhost/api/data
```

### Run playwrite tests
```bash
docker compose --profile test up
```

### Stop services
```bash
docker compose down
```

### Cleanup docker
```bash
docker volume prune && docker system prune
```
---

## Services

### Caddy
Reverse proxy with additional rate limit plugin. Manages self-signed ssl certificates.

### FastAPI
A python based api only gateway protected by docker secrets file. Being python based, can use `subprocess` function to make external calls to AQL platform applications. Also calls LLM RAG using aql docs as source.

### Frontend
A Typescript / Angular simple page that displays api data.

### Keycloak
OAuth identity provider for Mcp in FastAPI service.

### Node
A nodejs express BFF (backend for frontend) gateway protected by docker secrets file.

### OpenLDAP
User repository.

### Ollama
An AI agent to answer questions about AQL.

### Playwrite
Tests browser and api.

### Postgres
Holds RAG chunks and users' search history.

### Radis
Caching layer for langgraph in FastAPI service.

---

## Creating docker secrets
```bash
openssl rand -hex 32
```

---

## How docker secrets are shared
```text
             Docker secret
                  │
          ┌───────┴────────┐
          ▼                ▼
       Node.js           FastAPI
          │                │
          └── same key ────┘
```

---
## Network Flow

```text
                  PUBLIC
        ┌───────────┼───────────┐
        │           │           │
      Caddy      frontend     MinIO
        │                       │
        │                       │
        └───────────────────────┘

                  BACKEND
        ┌───────────┼───────────┐
        │           │           │
       Node      FastAPI       MinIO
```
---

## System Flow

```mermaid
flowchart TB
    %% Application Architecture
    node_0["Browser"]
    node_1["Frontend"]
    node_0 --> node_1
    node_2["Caddy"]
    node_1 --> node_2
    node_3["Node"]
    node_2 --> node_3
    node_4["FastAPI"]
    node_3 --> node_4
```

## Reference
This is a web implementation of a [CLI tool](https://github.com/bearddaniel80-netizen/aql-public.git).