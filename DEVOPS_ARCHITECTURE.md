# TradeDoc AI — Enterprise DevOps Architecture & End-to-End Flow

This document explains **every DevOps tool** in the **TradeDoc AI** project, **why** it is used, and **how all the pieces connect together**—from writing code on a laptop to automated testing, containerization, registry publishing, and cloud/Kubernetes deployment.

> **Legend:**  
> ✅ **Implemented Now** — Built and verified in this repository  
> 🔜 **Planned Roadmap** — Next enterprise layers to add

---

## 1. End-to-End Pipeline Flow (Code $\rightarrow$ Production)

```mermaid
flowchart LR
    Dev["1. Developer<br/>(VS Code / WSL)"] -->|"git push (feature/* -> dev -> main)"| GH["2. GitHub<br/>(Protected main + PRs)"]
    
    GH -->|"PR / Push Trigger"| GHA["3a. GitHub Actions ✅<br/>(.github/workflows/ci.yml)"]
    GH -->|"pollSCM / Webhook"| JEK["3b. Jenkins ✅<br/>(Jenkinsfile)"]
    
    GHA -->|"4/4 Checks Pass"| PR["PR Merge Approved"]
    JEK -->|"Tests Pass + main/dev branch"| DH["4. Docker Hub Registry ✅<br/>(bct_project-backend/frontend)"]
    
    TF["5. Terraform + Ansible 🔜<br/>(AWS VPC, EC2, S3)"] -->|"Provisions & Configures"| K8S["6. Kubernetes + ArgoCD 🔜<br/>(or EC2 Docker Compose)"]
    DH -->|"docker pull / ArgoCD Sync"| K8S
    K8S -->|"Exposes /metrics"| MON["7. Prometheus + Grafana 🔜<br/>(Dashboards & Alerts)"]
```

---

## 2. How Each Tool Works & Connects

### Layer 1: Version Control & Branching Governance (Git + GitHub) ✅
- **Files:** `.gitignore`, GitHub `main` Branch Protection Rules
- **Role:** Single source of truth for both application code and DevOps-as-Code (`Dockerfile`, `docker-compose.yml`, `Jenkinsfile`, `.github/workflows/ci.yml`).
- **How it connects:**
  - Developers work on **`feature/*`** branches $\rightarrow$ merge via **Pull Request** into **`dev`** $\rightarrow$ merge into **`main`**.
  - **Branch protection on `main`** blocks direct pushes and broken PRs until automated CI checks pass.
  - `.gitignore` ensures secrets (`.env`), local virtualenvs (`bct_venv`), and `node_modules` never enter Git.

---

### Layer 2: Containerization (Docker) ✅
- **Files:**
  - `frontend/frontend/Dockerfile` + `.dockerignore` (`node:20-alpine`, port `3000`)
  - `backend/backend/Dockerfile` + `.dockerignore` (`python:3.12-slim` + `poppler-utils`, port `8000`)
- **Role:** Packages each service with its exact OS, runtime, and dependencies so *"it runs on my laptop"* becomes *"it runs identically everywhere."*
- **How it connects:**
  - **`.dockerignore`** filters out `.env` secrets, `node_modules`, `bct_venv`, and `data/` before Docker builds.
  - **Layer caching** (`COPY package*.json` / `requirements.txt` before source code) keeps rebuilds down to ~4 seconds.
  - **Build-time vs. Runtime separation:**
    - Frontend receives `NEXT_PUBLIC_API_URL` at **build time** (`ARG` + `ENV` before `npm run build`), because browser JS runs on the user's PC.
    - Backend receives secrets (`JWT_SECRET`, `GROQ_API_KEY`, `MONGODB_URI`, Sepolia key) at **runtime** (`--env-file`), never baked into the image.

---

### Layer 3: Local Multi-Service Orchestration (Docker Compose + Nginx) ✅
- **Files:** `docker-compose.yml`, `nginx/default.conf`
- **Role:** Wires all 4 containers together behind a single port `:80` entry point with one command (`docker compose up -d --build`).
- **How it connects:**

```text
User Browser (http://localhost — Port 80, single origin)
   │
   ▼  Port 80:80
┌──────────────────────────────────────────┐
│ trade-doc-nginx (nginx:alpine, :ro conf) │  (50M max upload size)
└──────┬───────────────────────────┬───────┘
       │ / (all UI pages)          │ /api/* & /health
       ▼                           ▼
┌──────────────────────┐    ┌─────────────────────────────┐      ┌──────────────────────────┐
│ trade-doc-frontend   │    │ trade-doc-backend (FastAPI) │─────►│ Volume: tradedoc-backend │ (/app/data uploads)
│ (Next.js, :3000)     │    │ (Port 8000, API_URL="")     │      └──────────────────────────┘
└──────────────────────┘    └──────────────┬──────────────┘
                                           │  Internal Bridge Network: trade-doc-ntw
                                           │  (Atlas .env or mongodb://mongodb:27017)
                                           ▼
                            ┌─────────────────────────────┐      ┌──────────────────────────┐
                            │ trade-doc-mongo (mongo:7)   │─────►│ Volume: tradedoc_mongo   │ (/data/db persistence)
                            └─────────────────────────────┘      └──────────────────────────┘
```

- **Healthchecks & Boot Order:** `mongodb` (`mongosh ping`) $\rightarrow$ `backend` (`/health`) $\rightarrow$ `frontend` $\rightarrow$ `nginx` (`depends_on: backend healthy + frontend started`).
- **Same-Origin Routing:** Building `frontend` with `NEXT_PUBLIC_API_URL=""` routes API calls to `/api/v1/...` through Nginx, eliminating CORS headaches on `localhost` and future AWS EC2 IPs.

---

### Layer 4: Continuous Integration & Artifact Publishing (Dual CI) ✅

We implemented **both** industry-standard CI tools so you get hands-on mastery of self-hosted pipelines *and* cloud-native workflows:

| Feature | **GitHub Actions** (`.github/workflows/ci.yml`) ✅ | **Jenkins** (`Jenkinsfile`) ✅ |
| :--- | :--- | :--- |
| **Where it runs** | Ephemeral GitHub Cloud VMs (`ubuntu-latest`) | Self-hosted Multibranch Pipeline (`TradeDoc-CI`) |
| **Trigger** | Instant on `push` & `pull_request` (`dev`, `main`) | `pollSCM('H/5 * * * *')` (or GitHub Webhook on EC2) |
| **Parallelism** | `validate-compose`, `backend-tests`, `frontend-lint` run in parallel; `docker-build` waits via `needs:` | `parallel { Backend Unit Tests, Frontend Lint }` inside Stage 3 |
| **Database Testing** | Spins up an isolated **`mongo:7` service container** on `localhost:27017` to run all 10 `pytest` suites | Runs unit tests (`--ignore` integration test) inside built container + publishes JUnit XML |
| **Secrets & Registry** | Copies `.env.example` $\rightarrow$ `.env`, uses `DOCKERHUB_USERNAME`/`TOKEN` secrets + `docker/login-action@v3` to push `:dev`/`:main` on merge | Uses Jenkins Credentials (`dockerhub-creds`), pushes `:dev-N`/`:main-N` to **Docker Hub** only on `main`/`dev`, and runs `docker logout` in `post` |

---

### Layer 5: Cloud Infrastructure & Configuration (Terraform + Ansible) 🔜
- **Where it fits:** Replaces manual cloud setup with **Infrastructure as Code (IaC)**.
- **How they work together:**
  - **Terraform** provisions the AWS infrastructure: **VPC**, **Subnets**, **Security Groups** (ports `80/443`, `8000`, `3000`, `22`), **EC2** instances (e.g., Controller + Agent / App Host), and **S3** bucket (moving uploaded PDFs off local disk into durable cloud object storage).
  - **Ansible** configures the newly created EC2s automatically (installs Docker, sets up Nginx reverse proxy / SSL, deploys `docker-compose.yml`).

---

### Layer 6: Production Orchestration & GitOps (Kubernetes + ArgoCD) 🔜
- **Where it fits:** Scales **TradeDoc AI** beyond a single server.
- **How they work together:**
  - **Ingress Controller:** Cluster-level equivalent of our `nginx/default.conf` reverse proxy on port `80/443`.
  - **Kubernetes (`k8s/`):** Runs `Deployment`s (self-healing replicas), `Service`s (internal DNS), `ConfigMap`s, and `Secret`s using the images pushed to **Docker Hub** by Jenkins.
  - **ArgoCD (GitOps CD):** Watches the `k8s/` folder in GitHub—when CI pushes a new image tag and updates `k8s/`, ArgoCD automatically syncs the cluster to match Git.

---

### Layer 7: Observability & Monitoring (Prometheus + Grafana) 🔜
- **Where it fits:** Tells you *before* users complain when the app is slow, crashing, or out of memory.
- **How they work together:**
  - **Prometheus** scrapes `/metrics` from FastAPI and container metrics (CPU, RAM, HTTP latency, 5xx error rates).
  - **Grafana** turns those metrics into live dashboards and alerts.

---

## 3. Quick Summary: Which File Owns What?

| File / Folder | Tool | Responsibility | Status |
| :--- | :--- | :--- | :--- |
| `.gitignore` | Git | Keeps secrets, venvs, and build artifacts out of GitHub | ✅ Done |
| `frontend/frontend/Dockerfile` & `.dockerignore` | Docker | Packages Next.js 15 (`node:20-alpine`) with build-time `API_URL` | ✅ Done |
| `backend/backend/Dockerfile` & `.dockerignore` | Docker | Packages FastAPI + `poppler-utils` (`python:3.12-slim`) | ✅ Done |
| `docker-compose.yml` | Docker Compose | Runs Mongo + Backend + Frontend + Nginx with healthchecks & volumes | ✅ Done |
| `nginx/default.conf` | Nginx | Reverse proxy on `:80` (`/` $\rightarrow$ Next.js, `/api/` & `/health` $\rightarrow$ FastAPI, `50M` uploads) | ✅ Done |
| `Jenkinsfile` | Jenkins | Multibranch CI: build, parallel tests, branch-gated Docker Hub push | ✅ Done |
| `.github/workflows/ci.yml` | GitHub Actions | PR/Push CI: Compose check, live `mongo:7` tests, lint/build, Docker build | ✅ Done |
| `infra/terraform/` & `ansible/` | Terraform + Ansible | Provision & configure AWS VPC, EC2, and S3 | 🔜 Planned |
| `k8s/` + `monitoring/` | K8s, ArgoCD, Prometheus, Grafana | Cluster deployment, GitOps CD, and observability | 🔜 Planned |
