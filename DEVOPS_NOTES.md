# DevOps Fresher Showcase & Engineering Log — TradeDoc AI

A complete, end-to-end record of everything I built, debugged, and ran from the terminal while containerizing **TradeDoc AI** (**Next.js 15** frontend, **FastAPI** backend, **MongoDB Atlas**, and **Sepolia Web3** attestation) from scratch for **GitHub**, **LinkedIn**, **Resume**, and **DevOps Fresher interviews**.

> **Approach:** I intentionally removed the pre-existing backend Docker files (`Dockerfile`, `docker-compose.yml`, `.dockerignore`) to start from a **blank canvas**—writing, testing, and understanding every configuration and terminal command myself.

---

## 1. Progress Checklist

- [x] **Local Stack Setup & Verification** — Set up Python venv (`bct_venv`), seeded MongoDB Atlas, launched FastAPI (`8000`) and Next.js (`3000`), verified `/health`, JWT login, and Sepolia on-chain attestation status
- [x] **Codebase DevOps Audit** — Mapped long-running services vs. one-time jobs, OS deps (`poppler-utils` / `pymupdf`), build-time vs. runtime env vars, and persistent data paths
- [x] **Clean Slate Reset** — Removed pre-existing backend Docker files to rebuild everything from scratch
- [x] **Frontend `Dockerfile` (`frontend/frontend/Dockerfile`)** — `node:20-alpine`, layer caching (`package*.json` before source), `npm ci`, `ARG`/`ENV` for `NEXT_PUBLIC_API_URL`, `npm run build`, `EXPOSE 3000`, `CMD ["npm","run","start"]`
- [x] **Frontend `.dockerignore` (`frontend/frontend/.dockerignore`)** — Excluded `node_modules`, `.next`, `.env*` (keeping `.env.example`), `.git`, `Dockerfile*`, and logs
- [x] **Frontend Container Test** — Built `my-frontend_bct` and verified running container `trade-doc-frontend` (`0.0.0.0:3000->3000/tcp`) via `docker ps`
- [x] **Backend `.dockerignore` (`backend/backend/.dockerignore`)** — Excluded `.env*` (keeping `.env.example`), `bct_venv`/venvs, `__pycache__/`, `data/`, `tests/`, `docs/`, `*.md`, `.git`, and `Dockerfile*`
- [x] **Backend `Dockerfile` (`backend/backend/Dockerfile`)** — `python:3.12-slim`, `poppler-utils` + apt cleanup, `requirements.txt` layer caching (`pip install --no-cache-dir`), `COPY app ./app`, `PYTHONUNBUFFERED=1`, `EXPOSE 8000`, exec-form `uvicorn` CMD; built `my-backend_bct` (`319.48kB` context)
- [x] **Backend Container Test** — Verified both `trade-doc-backend` (`0.0.0.0:8000->8000/tcp`) and `trade-doc-frontend` (`0.0.0.0:3000->3000/tcp`) running simultaneously via `docker ps`
- [ ] **Backend Hardening (Optional)** — Add non-root user & `HEALTHCHECK` to `backend/backend/Dockerfile`
- [x] **Root `docker-compose.yml`** — Orchestrated `mongodb` (`mongo:7`), `backend` (FastAPI), and `frontend` (Next.js) on bridge network `trade-doc-ntw` with persistent volumes (`tradedoc_mongo_data`, `tradedoc-backend_data`), `healthcheck`s, and `depends_on` (`condition: service_healthy`)
- [x] **Full-Stack Compose Test** — Ran `docker compose up -d --build`: `trade-doc-mongo` (`Healthy`, 8.7s), `trade-doc-backend` (`Healthy`, 23.3s), and `trade-doc-frontend` (`Started`, 23.1s) all up on `bct_project_trade-doc-ntw` with both named volumes created
- [x] **Git & GitHub Setup (`maheshsahu1410/Trade-DOC`)** — Initialized Git (`main` + `dev`), configured `.gitignore` & PAT auth in WSL, pushed both branches, and enabled `main` branch protection (PR required)
- [x] **CI/CD — Jenkins (`Jenkinsfile`)** — Multi-branch `TradeDoc-CI` pipeline passed on `feature/ci-pipeline` (`Checkout`, `Build Docker Images`, parallel `pytest` 44 passed / 4 skipped + `next lint` 0 errors, `when` branch gate skipped `Push` cleanly, `post` `docker logout`)
- [x] **Jenkins Stage 4 Test (`dev`)** — Merged `feature/ci-pipeline` $\rightarrow$ `dev`; all 4 stages passed (`44 passed, 4 skipped` + `0 ESLint errors`) and pushed `mahesh1410/bct_project-backend:dev-1` & `mahesh1410/bct_project-frontend:dev-1` live to Docker Hub (`Finished: SUCCESS`)
- [x] **CI/CD — GitHub Actions (`.github/workflows/ci.yml`)** — All 4 jobs (`validate-compose`, `backend-tests` with live `mongo:7` service, `frontend-lint` + `next build`, and `docker-build`) passed **`4/4`** on PRs and pushed **`mahesh1410/bct_project-backend:dev`** & **`bct_project-frontend:dev`** to Docker Hub via `docker/login-action@v3` + `COMPOSE_PROJECT_NAME=bct_project`
- [x] **Reverse Proxy (`Nginx` — `nginx/default.conf` + `docker-compose.yml`)** — Configured `nginx:alpine` on port `80:80` (`:ro` mount), `client_max_body_size 50M;`, routing `/` $\rightarrow$ `frontend:3000` and `/api/` + `/health` $\rightarrow$ `backend:8000` with `NEXT_PUBLIC_API_URL=""` *(live `/health` + login check & PR merge to `dev` next)*
- [ ] **Cloud Infrastructure (`Terraform` + `Ansible` on AWS)** — Provision VPC, Security Group, EC2 (host Docker Compose + Nginx), and S3 bucket (for uploaded PDFs)
- [ ] **Monitoring (`Prometheus` + `Grafana`)** — Metrics & dashboards for FastAPI and containers
- [ ] **Kubernetes + GitOps (`k8s/` + `ArgoCD`)** — Kubernetes manifests (`Deployment`, `Service`, `ConfigMap`, `Secret`) with ArgoCD auto-syncing `dev` & `prod`

---

## 2. End-to-End Engineering & Terminal Log (What I Actually Did)

### Phase A: Local Environment Setup & Debugging
1. **Python Virtual Environment & Dependencies (`backend/backend/`)**
   - Activated/managed `bct_venv` and installed backend packages via `pip install -r requirements.txt` (FastAPI, Uvicorn, PyMuPDF, Web3, PyMongo, etc.).
   - Seeded the cloud MongoDB Atlas database (`python -m app.scripts.seed`) and confirmed the admin user (`admin@example.com`) existed.
   - **Issue #1 Fixed (Windows PATH):** Running `uvicorn` directly failed with `CommandNotFoundException` because Python's `Scripts` folder wasn't on PATH. **Fix:** Launched via module mode: `python -m uvicorn app.main:app --reload --port 8000`.
2. **Frontend Setup (`frontend/frontend/`)**
   - Installed Node dependencies (`npm install`) and started the Next.js dev server (`npm run dev` on port `3000`).
3. **Live Verification**
   - Verified backend `/health` (`status: ok`, `database: mongodb`), `/api/v1/auth/login` (HTTP 200 JWT token), `/api/v1/attestation/status` (`mode: on-chain` on Sepolia), and Next.js HTTP 200 on `:3000`.
4. **Issue #2 Diagnosed (Cross-Machine Cloud DB vs. Local Disk Storage)**
   - Triggering OCR on an existing pack failed with `FileNotFoundError` pointing to another developer's path (`C:\Users\Nachiket\...`).
   - **Root Cause:** Metadata lived in shared MongoDB Atlas, while uploaded PDFs were stored on local disk (`data/uploads/`).
   - **Fix:** Added local fallback path resolution and a clear error message in `backend/backend/app/services/pipeline.py`.

### Phase B: Building Docker Setup from Scratch (Frontend First)
1. **Wrote `frontend/frontend/Dockerfile`** using the 5-step Dockerfile pattern (`FROM` $\rightarrow$ `WORKDIR` $\rightarrow$ `COPY package*.json` + `RUN npm ci` $\rightarrow$ `COPY . .` + `ARG`/`ENV` + `RUN npm run build` $\rightarrow$ `EXPOSE` + `CMD`).
2. **Fixed `Dockerfile` Syntax Bug:** Removed spaces around `=` in `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` and `ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL` (Docker rejects `KEY = val` with spaces).
3. **Added `frontend/frontend/.dockerignore`:** Prevented sending heavy local folders (`node_modules`, `.next`) and sensitive `.env` files into the Docker build context (`707.6kB`).
4. **Issue #3 Fixed (Stale Docker Hub Auth in WSL):** `docker build` failed on `FROM node:20-alpine` with `authentication required - incorrect username or password` due to stale credentials in `~/.docker/config.json`. **Fix:** Cleared stale auth (`docker logout`) / authenticated properly to pull public images.
5. **Issue #4 Fixed (`npm ci` Lockfile Mismatch Across OS):** `RUN npm ci` failed with `EUSAGE` (`Missing: @emnapi/runtime@1.11.3` and `@emnapi/core@1.11.3` from lockfile). **Fix:** Instead of weakening the Dockerfile to `npm install`, synced `package-lock.json` using the exact container runtime (`docker run --rm -v "$PWD":/app -w /app node:20-alpine npm install --package-lock-only`), then rebuilt cleanly.
6. **Verified Live Frontend Container:** Built `my-frontend_bct` and ran `trade-doc-frontend` mapped to `0.0.0.0:3000->3000/tcp` (`docker ps` confirmed `Up`).

### Phase C: Backend Containerization (Completed)
1. **Added `backend/backend/.dockerignore`:** Applied the 4-bucket `.dockerignore` audit (secrets `.env*`, local venvs `bct_venv`/caches, runtime `data/`, and docs/tests/Git/Docker files).
2. **Wrote & Built `backend/backend/Dockerfile`:**
   - Used `python:3.12-slim` (instead of Alpine, so C-extension wheels like `pymupdf`/`bcrypt` install without compiling).
   - Installed `poppler-utils` (needed by `pdf2image`) and removed `/var/lib/apt/lists/*` in a single `RUN` layer.
   - Copied `requirements.txt` and ran `pip install --no-cache-dir` *before* `COPY app ./app` for Docker layer caching.
   - Built `my-backend_bct` cleanly with only `319.48kB` build context transferred.
3. **Caught `JSONArgsRecommended` Warning:** First build ran while line 18 wasn't valid JSON array form; updated `CMD` to exec form `["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]` so `uvicorn` runs as PID 1 and handles `SIGTERM` cleanly.
4. **Issue #5 Diagnosed (`docker ps -a` Exited & MongoDB Atlas DNS `NXDOMAIN`):**
   - Container initially exited on startup; checked `docker logs trade-doc-backend` and found `dns.resolver.NXDOMAIN` resolving the external MongoDB Atlas SRV host (`_mongodb._tcp.bctcluster.m0zdhbk.mongodb.net`), which succeeded on subsequent start (`Uvicorn running on http://0.0.0.0:8000`).
   - **Key Takeaway / Next Experiment:** Relying on external cloud DB DNS can fail on network/WSL DNS hiccups—next step is testing a local `mongo:7` service inside `docker-compose.yml` (`MONGODB_URI=mongodb://mongodb:27017`) so all services run reliably on an internal Docker network.

### Phase D: Multi-Service Orchestration (`docker-compose.yml`)
1. **Wrote Root `docker-compose.yml`:**
   - Orchestrates 3 services: `mongodb` (`mongo:7`), `backend` (`./backend/backend`), and `frontend` (`./frontend/frontend`).
   - Configured a custom bridge network (`trade-doc-ntw`) and 2 named volumes (`tradedoc_mongo_data:/data/db`, `tradedoc-backend_data:/app/data`).
   - Added `healthcheck`s (`mongosh` ping on `mongodb`, Python `/health` check on `backend`) and `depends_on: condition: service_healthy` for ordered startup (`mongodb` $\rightarrow$ `backend` $\rightarrow$ `frontend`).
   - Passed `env_file: ./backend/backend/.env` + `environment: MONGODB_URI: mongodb://mongodb:27017` so `backend` uses the internal `mongo:7` container inside Compose.
   - Passed `args: NEXT_PUBLIC_API_URL: http://localhost:8000` to `frontend` at build time (browser runs on host PC, not inside Docker bridge network).
2. **Validated YAML with `docker compose config`:** Caught and fixed a 2-space YAML indentation bug (`services.frontend.depends_on.networks must be a mapping`) where `networks:` and `restart:` were accidentally nested inside `depends_on:`.
3. **Full-Stack Compose Launch (`docker compose up -d --build`):**
   - Pulled `mongo:7`, built both `bct_project-backend` (3.9s, cached) and `bct_project-frontend` (4.0s, cached).
   - Created `bct_project_trade-doc-ntw` bridge network and both volumes (`bct_project_tradedoc_mongo_data`, `bct_project_tradedoc-backend_data`).
   - Verified ordered startup via `docker ps`: `trade-doc-mongo` (`healthy`), `trade-doc-backend` (`healthy`), and `trade-doc-frontend` (`Up`).
4. **Local Docker DB vs. Cloud MongoDB Atlas Toggle:**
   - Kept `backend/backend/.env` pointing to Atlas for shared cloud data, while `docker-compose.yml` supports toggling `environment: MONGODB_URI: mongodb://mongodb:27017` (currently commented out to use Atlas from `.env`, or uncomment to use the isolated local `mongo:7` container).
   - Verified `app/core/mongo.py` safely handles single-node Docker MongoDB (without replica-set transactions) as well as Atlas replica sets.

### Phase E: Git & GitHub Workflow (`main` + `dev`)
1. **Initialized Local Repo & `.gitignore`:** Ran `git init -b main` (setting `main` as default branch), committed the Dockerized project (`git add .` $\rightarrow$ `git commit -m "chore: initial project with Dockerfiles and docker-compose setup"`), and created a `dev` branch (`git checkout -b dev`).
2. **Issue #6 Fixed (GitHub Password Auth Removed):** `git push -u origin main` failed with `Password authentication is not supported for Git operations`. **Fix:** Generated a GitHub Personal Access Token (`repo` scope), enabled `git config --global credential.helper store` in WSL, and pushed both `main` and `dev` to `https://github.com/maheshsahu1410/Trade-DOC.git`.
3. **Branch Protection on `main`:** Configured GitHub **Settings $\rightarrow$ Branches** rule for `main` requiring a Pull Request before merging so all new DevOps work happens safely on `dev` / feature branches.

### Phase F: Jenkins CI/CD & Declarative `Jenkinsfile` (Passing on `feature/ci-pipeline`)
1. **Created Feature Branch (`feature/ci-pipeline`):** Branched locally off `dev` (`git checkout -b feature/ci-pipeline`) and pushed to GitHub.
2. **Configured Jenkins & Multibranch Pipeline (`TradeDoc-CI`):**
   - Practiced containerized Jenkins (`jenkins/jenkins:lts` with `jenkins_home` + `/var/run/docker.sock`) and ran the live Multibranch Pipeline on native WSL Jenkins (`/var/lib/jenkins`) scanning `main`, `dev`, and `feature/ci-pipeline`.
   - Configured Docker Hub credentials (`dockerhub-creds`) in Jenkins Credentials Vault (`_USR` + masked `_PSW`).
3. **Audited Repo Tests & Built 4-Stage `Jenkinsfile`:**
   - **Stage 1 (`Checkout`)** $\rightarrow$ `checkout scm`
   - **Stage 2 (`Build Docker Images`)** $\rightarrow$ Builds `mahesh1410/bct_project-backend:${IMAGE_TAG}` and `mahesh1410/bct_project-frontend:${IMAGE_TAG}`
   - **Stage 3 (`Run Tests` in `parallel`)** $\rightarrow$ Runs `Backend Unit Tests` (`44 passed, 4 skipped` in 4.10s + `test-results.xml`) simultaneously with `Frontend Lint` (`next lint` — `No ESLint warnings or errors`)
   - **Stage 4 (`Push to Docker Hub`)** $\rightarrow$ Guarded by `when { anyOf { branch 'main'; branch 'dev' } }` with `docker login --password-stdin`
   - **Post Actions** $\rightarrow$ `always { sh 'docker logout || true' }` + status echo
4. **Issue #7 Fixed (Invalid Docker Tag from Git Branch `/`):**
   - First build failed on `mahesh1410/bct_project-backend:feature/ci-pipeline-1` (`invalid reference format`) because Docker tags cannot contain `/`.
   - **Fix:** Sanitized `BRANCH_NAME` in Groovy: `IMAGE_TAG = "${(env.BRANCH_NAME ?: 'local').replaceAll('/','-')}-${env.BUILD_NUMBER}"` $\rightarrow$ `feature-ci-pipeline-2`.
5. **Issue #8 Fixed (Workspace Path in Native vs. Containerized Jenkins):**
   - Console logs showed `/var/lib/jenkins/workspace/...` (native WSL Jenkins) rather than `/var/jenkins_home/...` (Docker container). Switched backend test mount to `-v "${WORKSPACE}/backend/backend:/work" -w /work`.
6. **Verified Green Pipeline Run (`Finished: SUCCESS`):**
   - `feature/ci-pipeline` passed Stages 1–3, skipped Stage 4 (`when` conditional), and ran `docker logout` in `post`.

### Phase G: Cloud CI with GitHub Actions (`.github/workflows/ci.yml`)
1. **Created Branch & Workflow (`feature/github-actions`):** Built a 4-job YAML workflow triggered on `push` and `pull_request` to `dev` and `main`:
   - **`validate-compose`:** Validates `docker-compose.yml` (`docker compose config -q`).
   - **`backend-tests`:** Spins up an isolated **`mongo:7` service container** (with `mongosh` healthcheck), installs Python deps + `pytest` + `python-dotenv` with `pip` caching, and runs **all 10 test files** (including live MongoDB integration test `test_end_to_end_bilateral.py`).
   - **`frontend-lint`:** Sets up Node 20 with `npm` caching and runs `npm ci`, `npm run lint`, and `npm run build`.
   - **`docker-build`:** Uses `needs: [validate-compose, backend-tests, frontend-lint]` to wait for all 3 parallel jobs, then builds both Docker images (`docker compose build`).
2. **Issue #9 Fixed (Missing `.env` on GitHub Cloud Runner):**
   - First run failed on `docker compose config -q` (`backend/backend/.env not found`) because `.env` is safely gitignored.
   - **Fix:** Added `cp backend/backend/.env.example backend/backend/.env` before `docker compose` commands in `validate-compose` and `docker-build` (also verifies `.env.example` stays valid!).
3. **Verified Green PR Check (`4/4` Passed in `3m 26s`):** All 4 jobs passed on Pull Request #1 (`feature/github-actions` $\rightarrow$ `dev`) and merged into `dev`.
4. **Added Cloud Docker Hub Push (`docker/login-action@v3`):** Configured `DOCKERHUB_USERNAME` & `DOCKERHUB_TOKEN` repository secrets, pinned `COMPOSE_PROJECT_NAME: bct_project` for consistent image names, gated `docker tag` + `docker push` behind `if: github.event_name == 'push' && (dev || main)`, and verified live `:dev` images pushed to Docker Hub (`mahesh1410/bct_project-backend:dev` & `bct_project-frontend:dev`).

### Phase H: Nginx Reverse Proxy (`nginx/default.conf` on `feature/nginx-proxy`)
1. **Created `nginx/default.conf`:**
   - Set `listen 80;` and `client_max_body_size 50M;` (matching backend `MAX_UPLOAD_MB=50` so Nginx doesn't reject PDF uploads above its 1 MB default).
   - Routed `/api/` and `/health` $\rightarrow$ `http://backend:8000`, and `/` $\rightarrow$ `http://frontend:3000` with `Host`, `X-Real-IP`, `X-Forwarded-For`, and `X-Forwarded-Proto` proxy headers.
2. **Wired Nginx Into `docker-compose.yml` & Frontend:**
   - Set `NEXT_PUBLIC_API_URL: ""` in `docker-compose.yml` (and `ARG NEXT_PUBLIC_API_URL=""` in `frontend/frontend/Dockerfile`). Because `src/lib/api.js` uses `??`, empty string keeps relative `/api/v1/...` paths—working identically on `http://localhost` and future cloud IPs.
   - Added `nginx` service (`nginx:alpine`, `80:80`, read-only bind mount `./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro`, `depends_on` `backend` healthy + `frontend` started).
3. **Issues Fixed During Setup:**
   - **Issue #10 (Nginx directive syntax):** Fixed `client_max_body_size = 50M;` $\rightarrow$ `client_max_body_size 50M;` (Nginx configs do not use `=`).
   - **Issue #11 (Image/path typo):** Fixed `ngnix:apline` & `./ngnix/...` in `docker-compose.yml` $\rightarrow$ `nginx:alpine` & `./nginx/...`.
   - **Issue #12 (`Dockerfile` `ARG` space syntax):** `RUN npm run build` failed with exit code 1 due to `ARG NEXT_PUBLIC_API_URL= ""` (space after `=`). Fixed to `ARG NEXT_PUBLIC_API_URL=""`.
   - **Issue #13 (WSL Reboot `docker.sock` reset on native Jenkins):** Background `pollSCM` failed on `/var/run/docker.sock` permission denied after reboot; documented `sudo usermod -aG docker jenkins && sudo chmod 666 /var/run/docker.sock` (or `sudo systemctl stop jenkins` while working locally).

---

## 3. Terminal & CLI Command Reference

### Local App Commands (Without Docker)
```powershell
# Backend (from backend/backend/)
pip install -r requirements.txt
python -m app.scripts.seed
python -m uvicorn app.main:app --reload --port 8000

# Frontend (from frontend/frontend/)
npm install
npm run dev
```

### Docker Build & Run Commands (from `frontend/frontend/`)
```powershell
# Build image (uses default ARG NEXT_PUBLIC_API_URL=http://localhost:8000)
docker build -t tradedoc-frontend .

# Build with custom backend API URL (e.g., staging/production)
docker build --build-arg NEXT_PUBLIC_API_URL=https://api.example.com -t tradedoc-frontend .

# Run container with standard port mapping (Host :3000 -> Container :3000)
docker run -d -p 3000:3000 --name frontend tradedoc-frontend

# Port-mapping experiment (Host :3030 -> Container :3000)
docker run -d -p 3030:3000 --name frontend-exp tradedoc-frontend
```

### Docker Build & Run Commands (from `backend/backend/`)
```powershell
# Build backend image
docker build -t my-backend_bct .

# Run backend passing secrets/config at runtime via --env-file (never baked into image)
docker run -d -p 8000:8000 --env-file .env --name trade-doc-backend my-backend_bct

# Debug exited/running container logs & verify health
docker logs trade-doc-backend
curl http://localhost:8000/health
```

### Docker Compose Commands (from Project Root)
```powershell
docker compose config                                  # Validate YAML syntax before building
docker compose up --build -d                           # Build images & start mongodb + backend + frontend
docker compose ps                                      # Check container status & healthchecks
docker compose logs -f                                 # Stream logs from all services
docker compose exec backend python -m app.scripts.seed # Seed admin user into local MongoDB
docker compose exec mongodb mongosh tradedoc --eval "db.getCollectionNames()"  # Inspect collections
docker compose down                                    # Stop & remove containers (keeps volumes/data)
docker compose down -v                                 # Stop & DELETE volumes (wipes DB & uploads!)
```

### Git & GitHub Workflow Commands
```bash
git init -b main                                       # Initialize repo with 'main' branch
git add .                                              # Stage all non-ignored files
git commit -m "chore: initial project..."              # Commit snapshot locally (.git/)
git checkout -b dev                                    # Create & switch to 'dev' branch
git remote add origin https://github.com/maheshsahu1410/Trade-DOC.git
git config --global credential.helper store            # Save PAT in WSL credential store
git push -u origin main                                # Push & track 'main' on GitHub
git push -u origin dev                                 # Push & track 'dev' on GitHub
```

### Local Jenkins Container Setup Commands (WSL)
```bash
# Start Jenkins with persistent volume + Docker socket access
docker run -d --name jenkins-local -p 8080:8080 -p 50000:50000 -v jenkins_home:/var/jenkins_home -v /var/run/docker.sock:/var/run/docker.sock jenkins/jenkins:lts

# Install Docker CLI inside Jenkins & grant socket permissions
docker exec -u root jenkins-local bash -c "apt-get update && apt-get install -y docker.io && chmod 666 /var/run/docker.sock"

# Verify Jenkins user can control host Docker via docker.sock
docker exec jenkins-local docker ps

# Get initial unlock password for http://localhost:8080
docker exec jenkins-local cat /var/jenkins_home/secrets/initialAdminPassword
```

### Feature Branching & CI Test Commands
```bash
git checkout -b feature/ci-pipeline    # Create local feature branch off current branch (dev)
git branch -a                          # Check local vs remote (origin/*) branches
git push -u origin feature/ci-pipeline # Publish feature branch to GitHub
```

### Everyday Container Management Commands
```powershell
docker ps                  # List running containers
docker ps -a               # List all containers (including stopped)
docker logs -f frontend    # Stream live container logs
docker stop frontend       # Stop a running container
docker rm frontend         # Remove a stopped container
docker images              # List local Docker images
```

---

## 4. Core DevOps Concepts Learned (Interview-Ready)

### 1. How to Break Down *Any* Project for DevOps
- **1 process per container:** `frontend` (Next.js `:3000`), `backend` (FastAPI `:8000`), `mongodb` (`:27017`) run as separate services; `contracts` (Hardhat) is a one-time deployment job.
- **Audit system dependencies:** Check OS-level tools (e.g., `poppler-utils` for PDF rasterization), not just `requirements.txt` / `package.json`.
- **Separate secrets & config:** Never bake `.env` secrets (`JWT_SECRET`, API keys, private keys) into images. Use `.dockerignore` and runtime injection.
- **Identify stateful data:** Database files (`/data/db`) and uploaded PDFs (`data/uploads/`) require Docker volumes so restarts don't erase data.

### 2. Why `node:20-alpine` + Layer Caching + `npm ci`
- **`node:20-alpine`:** Minimal Linux base (~5 MB) $\rightarrow$ smaller images, faster pulls, smaller attack surface.
- **Layer caching:** Copying `package.json` and `package-lock.json` and running `npm ci` *before* `COPY . .` ensures Docker caches `node_modules` and only re-installs when dependencies actually change.
- **`npm ci` vs `npm install`:** `npm ci` reads `package-lock.json` strictly, deletes any stale `node_modules`, skips semver resolution (faster), and fails if `package.json` and `package-lock.json` are out of sync—ideal for Docker and CI/CD.

### 3. `ARG` vs `ENV` & Next.js `NEXT_PUBLIC_*`
- **`ARG`:** Exists **only during `docker build`** (overridden via `--build-arg`).
- **`ENV`:** Exists **during `docker build` AND at runtime (`docker run`)** (overridden via `-e`).
- **Next.js rule:** Any variable starting with `NEXT_PUBLIC_` (found by searching `process.env.` in `src/lib/api.js`) is **baked into the browser JS bundle at `npm run build` time**. Setting `ARG` + `ENV` before `RUN npm run build` lets you customize the API URL per environment without editing code.

### 4. `EXPOSE` vs `-p` & CORS
- **`EXPOSE 3000`** is **documentation only**; **`-p HOST:CONTAINER`** actually publishes the port.
- Mapping `-p 3030:3000` serves the UI at `http://localhost:3030`, but API calls to FastAPI require `"http://localhost:3030"` in backend `CORS_ORIGINS`—otherwise the browser blocks requests with a CORS error.

### 5. `.dockerignore` Security & Speed
- Excluding `node_modules`, `.next`, and `.env*` prevents slow build contexts, avoids OS binary mismatches (Windows `node_modules` copied into Linux Alpine), and keeps secrets out of image layers.

### 6. Doubts & Questions Clarified Along the Way (Log)
- **Why `npm ci` instead of `npm install`?** `npm ci` strictly follows `package-lock.json`, deletes stale `node_modules`, skips version resolution, and catches lockfile mismatches early.
- **How to know which env vars a Dockerfile needs?** Search `process.env.` / `BaseSettings` and check `.env.example`. `NEXT_PUBLIC_*` vars are inlined during `npm run build`, so they need `ARG` + `ENV` before `RUN npm run build`.
- **What happens if I omit `--name` in `docker run`?** Positional args *after* `<image>` are treated as the container's startup command (e.g., `docker run ... my-frontend_bct` vs `--name trade-doc-frontend my-frontend_bct`).
- **How to pick `-p <host>:<container>` ports?** Container port comes from the app (`EXPOSE 3000` / `8000`); host port must match what the browser & backend `CORS_ORIGINS` expect (`3000:3000`, or `3030:3000` if `http://localhost:3030` is added to `CORS_ORIGINS`).
- **What does `docker run --rm -v "$PWD":/app -w /app node:20-alpine npm install --package-lock-only` do?** Runs a temporary container mounted to the current folder to regenerate `package-lock.json` without creating `node_modules`, then auto-deletes the container (`--rm`).
- **Why does Compose `frontend` use `http://localhost:8000` while `backend` uses `mongodb://mongodb:27017`?** Browser JS runs on the host machine (`localhost:8000`), whereas `backend` $\rightarrow$ `mongodb` runs container-to-container over the `trade-doc-ntw` Docker bridge network.
- **How does `docker-compose.yml` relate to `docker run`?** Every Compose key (`build.args`, `ports`, `volumes`, `networks`, `env_file`, `restart`) maps 1-to-1 to manual `docker build` / `docker run` flags, plus `healthcheck` + `depends_on` for ordered startup.
- **What does `docker compose exec backend python -m app.scripts.seed` do?** Runs `seed.py` inside the *already-running* `backend` container to populate `admin@example.com` when switching to an empty local `mongo:7` container (only needed once per fresh volume).
- **Where do `git commit` snapshots go before creating a GitHub repo?** Git is local-first—commits are stored inside `.git/` on your PC; GitHub login/PAT is only needed when running `git push`.
- **What does `git push -u origin main` + `git checkout -b dev` do?** `-u` links your local branch to GitHub so future `git push`/`git pull` need no arguments; `checkout -b dev` creates and switches to `dev` so `main` stays protected and stable.
- **Why did `git push` reject my GitHub password?** GitHub requires a **Personal Access Token (PAT)** instead of account passwords for CLI operations.
- **How does `-v LEFT:RIGHT` work (Named Volume vs. Bind Mount)?** Left = host/Docker, Right = inside container. No `/` on the left (`jenkins_home:/var/jenkins_home`) creates a Docker **named volume**; a path with `/` (`/var/run/docker.sock:/var/run/docker.sock`) is a **bind mount** to a real host path.
- **Why run `docker exec -u root ... apt-get install docker.io && chmod 666 /var/run/docker.sock`?** `jenkins/jenkins:lts` has no `docker` CLI, and `/var/run/docker.sock` is owned by `root`—without `-u root` and `chmod 666` (or `docker` group), pipelines hit `docker: not found` or `Permission denied`.
- **Is `${DOCKERHUB_CREDS_USR}/bct_project-backend` a container name or image name?** It is a **Docker Hub image name** (`<username>/<repo>:<tag>`), required whenever pushing to Docker Hub (`docker push`).
- **Why single quotes `'...'` in Jenkins `sh '...'`?** Single quotes pass `${VAR}` straight to Linux/bash instead of Groovy interpolation, keeping `credentials()` secrets masked (`****`) in console logs.
- **Enterprise workflow & tools order (including ArgoCD):** `Docker & Compose` $\rightarrow$ `Git branches (feature/* -> dev -> main) + CI (Jenkins / GitHub Actions)` $\rightarrow$ `Terraform + Ansible (AWS)` $\rightarrow$ `Prometheus + Grafana` $\rightarrow$ `Kubernetes` $\rightarrow$ `ArgoCD (GitOps pull-based CD watching k8s/ in Git)`.
- **Do I need an EC2 public IP for Jenkins?** Only if using a **GitHub Webhook** (`githubPush()`), because GitHub needs a public URL to push events to. Locally, `pollSCM('H/5 * * * *')` works for \$0 without a public IP (or `ngrok` can tunnel locally).
- **Does `git checkout -b feature/ci-pipeline` push to GitHub?** No—it creates the branch **locally on your PC** from your current branch (`dev`). GitHub only sees it after `git push -u origin feature/ci-pipeline`.
- **In enterprise DevOps, who writes the tests in the CI pipeline?** Developers/QA write unit & integration tests; DevOps discovers existing test/lint scripts (`package.json`, `tests/`, `requirements.txt`), wires them into CI gates, provides DB/test containers, and publishes reports (`junit`).
- **Why `-p 50000:50000` when running `jenkins-local`?** `8080` serves the Jenkins web UI; `50000` is the agent communication port if external Jenkins worker nodes connect later.
- **How does `credentials('dockerhub-creds')` create `DOCKERHUB_CREDS_USR`?** Jenkins automatically creates `<NAME>_USR` and `<NAME>_PSW` from any `credentials('id')` binding and masks them in logs.
- **Why `--volumes-from jenkins-local -w "${WORKSPACE}/backend/backend"` in `Backend Unit Tests`?** `jenkins-local` has no Python and the backend image skipped `tests/`. `--volumes-from` shares `/var/jenkins_home` with the temporary container (avoiding host-path mount issues with `docker.sock`), `PYTHONPATH=.` lets `pytest` import `app`, and `--junitxml` + `junit` builds the Jenkins Pass/Fail trend chart.
- **Why is `Frontend Lint` just `docker run --rm ${FRONTEND_IMAGE}:${IMAGE_TAG} npm run lint`?** Because `frontend/frontend/Dockerfile` already installed ESLint (`npm ci`) and copied `src/` + `eslint.config.mjs` into the image. Passing `npm run lint` overrides `CMD ["npm","run","start"]` for a quick check.
- **What does `-t mahesh1410/bct_project-backend:feature-ci-pipeline-2 ./backend/backend` mean?** `-t` assigns `<dockerhub-user>/<repo>:<tag>` (needed so `docker push` knows which Docker Hub account/repo to target), while `./backend/backend` is the build context folder.
- **Why did `feature/ci-pipeline-1` fail in `docker build`?** Docker tags (after `:`) **cannot contain `/`**. Sanitizing with `.replaceAll('/','-')` converts `feature/ci-pipeline` $\rightarrow$ `feature-ci-pipeline-2`.
- **Why `cp backend/backend/.env.example backend/backend/.env` in GitHub Actions?** `.env` is in `.gitignore`, so it doesn't exist on GitHub's fresh `ubuntu-latest` VM; copying `.env.example` lets `docker compose config -q` and `docker compose build` pass without exposing real secrets.
- **How does `backend-tests` in `.github/workflows/ci.yml` run the MongoDB tests skipped in Jenkins?** GitHub Actions `services: mongodb: image: mongo:7` spins up a healthy temporary MongoDB 7 container on `localhost:27017` right next to the Ubuntu VM, letting `pytest -v` run full integration tests against `tradedoc_ci` without touching Atlas.

### 7. Small Critical Details to Always Remember (Interview & Real-World Gotchas)
- **Why `python:3.12-slim` instead of `python:3.12-alpine`?** Python libraries with C/C++ extensions (`pymupdf`, `pillow`, `bcrypt`) break or compile slowly on Alpine's `musl` libc; Debian-based `-slim` installs pre-built wheels fast.
- **Keep `apt-get update && apt-get install -y --no-install-recommends ... && rm -rf /var/lib/apt/lists/*` in ONE `RUN`:** Prevents stale apt cache issues and stops deleted cache files from staying trapped in an earlier Docker layer.
- **`pip install --no-cache-dir`:** Stops `pip` from storing `.whl` cache inside the image, saving ~100+ MB.
- **`COPY app ./app` vs `COPY app .`:** `COPY app .` dumps files directly into `/app` and breaks `uvicorn app.main:app` (`ModuleNotFoundError`); keeping `./app` preserves the package folder.
- **Exec form `CMD ["uvicorn", ...]` vs Shell form `CMD uvicorn ...`:** Square brackets run `uvicorn` as **PID 1**, so `docker stop` sends `SIGTERM` directly for clean DB shutdown (and avoids the `JSONArgsRecommended` warning).
- **Always `--host 0.0.0.0` (and NO `--reload`) inside Docker:** `127.0.0.1` blocks traffic from outside the container; `--reload` wastes CPU watching files.
- **How to find `CMD` in any unfamiliar project:** Check `package.json` (`"scripts"`) for Node, `requirements.txt` + `README.md` + grep for `FastAPI(`/`Flask(` for Python, and check `config.py` for host/port.
- **How to find `.dockerignore` entries in any folder:** Run `ls -la`, `du -sh *`, and check `.gitignore`, then filter 4 buckets: secrets (`.env*`), local venv/`node_modules`, nested caches (`**/__pycache__`), and runtime `data/`/docs.
- **`env_file:` vs `environment:` in Compose:** `env_file` loads all base secrets/config; `environment` **overrides** only Docker-specific values (like `MONGODB_URI=mongodb://mongodb:27017`) without editing `.env`.
- **Volume path format `<name>:<container_path>`:** Left is a Docker-managed volume name (`tradedoc_mongo_data`, `tradedoc-backend_data`); right is the exact path the app writes to (`/data/db` for `mongo:7`, `/app/data` from `config.py`). Keep DB and app upload volumes separate.
- **Healthcheck without `curl`:** `python:3.12-slim` has no `curl`, so use `python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"`.
- **YAML strictness:** Always use 2 spaces (never tabs), no spaces around `=` in `Dockerfile` `ARG`/`ENV`, and validate with `docker compose config` before building.
- **Jenkinsfile naming & syntax:** Must be named `Jenkinsfile` (capital `J`, no `.txt`/`.groovy` extension); watch spelling (`pipeline`, not `pipline`).
- **Multibranch vs. single Pipeline `BRANCH_NAME`:** `env.BRANCH_NAME` is auto-populated in a **Multibranch Pipeline**; using `${env.BRANCH_NAME ?: 'local'}` avoids `null-1` tags in single-branch jobs.
- **Declarative `Jenkinsfile` gotchas:** `anyOf` requires a capital `O` (not `anyof`); `stage('4 Push')` must sit *outside* `parallel { ... }` braces so push waits for tests; and always use `--password-stdin` for `docker login` + `always { sh 'docker logout || true' }`.
- **Native vs. Containerized Jenkins workspace (`docker.sock`):** Check `Running on Jenkins in ...` in console logs—`/var/lib/jenkins/workspace/...` (native WSL Jenkins) works with `-v "${WORKSPACE}/...:/work"`, whereas `/var/jenkins_home/...` (containerized Jenkins) needs `--volumes-from jenkins-local`.
- **Why `Nginx` Reverse Proxy solves `NEXT_PUBLIC_API_URL` on EC2/Cloud:** In [src/lib/api.js](file:///c:/Users/mahes/Desktop/CODING%20PROJECT/BCT_PROJECT/frontend/frontend/src/lib/api.js#L9), `API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"`. If built with `NEXT_PUBLIC_API_URL=http://localhost:8000`, browsers visiting a cloud EC2 IP (`http://<EC2-IP>:3000`) would wrongly call their own laptop instead of EC2. Putting **Nginx** on port `80` and building frontend with `NEXT_PUBLIC_API_URL=""` routes `/api/*` $\rightarrow$ `backend:8000` and `/` $\rightarrow$ `frontend:3000` on the same origin (zero CORS, works on any IP/domain).
- **CI does NOT host your app:** GitHub Actions & Jenkins only inspect/test/build/push images on temporary runners; `docker compose` on your laptop or AWS EC2 (Terraform) actually runs the live website.
- **Nginx gotchas (`nginx/default.conf`):** Default upload limit is **1 MB** (always raise `client_max_body_size 50M;` for PDF uploads), never put `=` in Nginx directives, end every directive with `;`, and mount config read-only (`:ro`).
- **Why `NEXT_PUBLIC_API_URL=""` works with `??` in JS:** `"" ?? "http://127.0.0.1:8000"` stays `""` (unlike `||`), letting browser calls hit `/api/v1/...` on the same origin through Nginx with zero CORS issues.

---

## 5. GitHub `README.md` Section (Ready to Publish)

```markdown
## DevOps & Containerization

I am containerizing **TradeDoc AI** from scratch to establish a reproducible, production-ready deployment workflow:

### Architecture & Services
- **Frontend (`Next.js 15`, Port `3000`)**: Containerized with `node:20-alpine`, build-layer caching (`package*.json` copied before source), deterministic installs via `npm ci`, `.dockerignore` context filtering, and build-time `ARG`/`ENV` injection for `NEXT_PUBLIC_API_URL`.
- **Backend (`FastAPI`, Port `8000`)**: Containerized with `python:3.12-slim`, `poppler-utils` OS dependency, `requirements.txt` layer caching (`pip install --no-cache-dir`), `.dockerignore` secret exclusion, runtime `--env-file .env`, and exec-form `uvicorn` startup.
- **Orchestration & Reverse Proxy (`docker-compose.yml` + `nginx/default.conf`)**: 4-container stack (`mongodb` `mongo:7`, `backend` FastAPI, `frontend` Next.js, and `nginx:alpine` on port `80`) wired on a `trade-doc-ntw` bridge network with named volumes (`tradedoc_mongo_data`, `tradedoc-backend_data`), `healthcheck`s, `depends_on` (`condition: service_healthy`), `50M` upload limits, and same-origin routing (`/` $\rightarrow$ Next.js, `/api/` & `/health` $\rightarrow$ FastAPI).
- **CI/CD (`Jenkinsfile` & `.github/workflows/ci.yml`)**: Dual CI pipelines—a multibranch Declarative **Jenkins** pipeline (`pollSCM`, masked Docker Hub `credentials()`, parallel `pytest` + `next lint`, branch-protected `docker push` on `dev`/`main`) and a 4-job **GitHub Actions** workflow (`validate-compose`, `backend-tests` with a live `mongo:7` service container, `frontend-lint` + `next build`, and `docker-build`). *(Terraform AWS IaC next.)*

### Quick Start (Docker Compose — From Project Root)
```bash
docker compose config                              # Validate YAML syntax
docker compose up --build -d                       # Build & start all 3 services
docker compose ps                                  # Check running & healthy status
docker compose exec backend python -m app.scripts.seed  # Seed local MongoDB
```

### Quick Docker Build & Run (Individual Containers)
```bash
# Frontend
cd frontend/frontend
docker build -t my-frontend_bct .
docker run -d -p 3000:3000 --name trade-doc-frontend my-frontend_bct

# Backend (pass secrets at runtime via --env-file)
cd ../../backend/backend
docker build -t my-backend_bct .
docker run -d -p 8000:8000 --env-file .env --name trade-doc-backend my-backend_bct
```
```

---

## 6. LinkedIn Post Draft (DevOps Fresher Showcase)

> 🚀 **Building My DevOps Foundations Hands-On: Containerizing a Full-Stack AI + Web3 Project from Scratch**
>
> Instead of using pre-generated Docker configs, I cleared the existing Docker files in my **TradeDoc AI** project (Next.js + FastAPI + MongoDB + Sepolia Web3) to build and understand every piece from a blank canvas.
>
> Here's what I built and debugged across **both** the Frontend & Backend containers:
>
> 1️⃣ **Real-world environment debugging:** Resolved Windows Python module execution (`python -m uvicorn`), synced an OS-mismatched `package-lock.json` inside `node:20-alpine` (`npm install --package-lock-only`) instead of weakening `npm ci`, and diagnosed container exit / `NXDOMAIN` DNS errors via `docker logs`.
> 2️⃣ **Optimized `Dockerfile`s:** Used `node:20-alpine` (frontend) and `python:3.12-slim` + `poppler-utils` (backend) with layer caching (`package*.json` / `requirements.txt` before app code) and `.dockerignore` to keep build contexts tiny (~319 KB backend, ~707 KB frontend) and secrets out of images.
> 3️⃣ **Build-time vs. Runtime config:** Injected `NEXT_PUBLIC_API_URL` at build time via `ARG` + `ENV`, while passing backend secrets safely at runtime with `--env-file .env`.
> 4️⃣ **Production habits & full-stack Compose orchestration:** Used exec-form `CMD ["uvicorn", ...]` for clean `SIGTERM` handling, wired `mongodb` (`mongo:7`), FastAPI, and Next.js in a root `docker-compose.yml` with a custom `bridge` network, separate named volumes, `healthcheck`s, `depends_on: service_healthy`, and `docker compose config` YAML validation—then launched all 3 containers cleanly with ~4s cached rebuilds.
>
> Next up: building a CI/CD pipeline (`Jenkinsfile` / GitHub Actions) and provisioning AWS infrastructure (`VPC`, `EC2`, `S3`) with Terraform.
>
> Open to **DevOps / Cloud Fresher** opportunities and feedback from the community! 🙌
>
> #DevOps #Docker #CloudEngineering #NextJS #FastAPI #LearningInPublic #Fresher #CI_CD

### LinkedIn Post Draft #2 (CI/CD + Jenkins Multibranch Pipeline)

> ⚙️ **DevOps Prep Log #2: Building an Enterprise Multibranch CI Pipeline with Jenkins + Docker**
>
> After containerizing **TradeDoc AI** (`Next.js` + `FastAPI` + `MongoDB`) with `docker-compose.yml`, I set up a `main` / `dev` / `feature/*` Git branching workflow with branch protection and built a 4-stage Declarative **`Jenkinsfile`**:
>
> 1️⃣ **Checkout & Build:** Tags images dynamically with sanitized branch + build numbers (`replaceAll('/', '-')` so feature branches like `feature/ci-pipeline` never fail Docker's `invalid reference format` check!).
> 2️⃣ **Parallel Quality Gate:** Runs backend `pytest` (**44 unit tests passed**) and frontend `next lint` (**0 ESLint errors**) *simultaneously* inside ephemeral containers (`docker run --rm`).
> 3️⃣ **Branch-Protected Push (`when`):** Feature branches build & test only—after merging to `dev`, Stage 4 automatically logged in securely (`--password-stdin` + masked Jenkins `credentials()`) and pushed `bct_project-backend:dev-1` & `bct_project-frontend:dev-1` to Docker Hub, with `post { always { docker logout } }`.
>
> Next up: adding **GitHub Actions** PR checks and provisioning AWS (`VPC`, `EC2`, `S3`) with **Terraform**.
>
> #DevOps #Jenkins #CICD #Docker #Git #LearningInPublic #CloudEngineering #Fresher

### LinkedIn Post Draft #3 (GitHub Actions + Live MongoDB Integration Tests)

> ⚡ **DevOps Prep Log #3: Cloud CI with GitHub Actions + Ephemeral `mongo:7` Service Containers (`4/4` Green PR Checks!)**
>
> To complement my local **Jenkins** pipeline on **TradeDoc AI**, I built a 4-job **GitHub Actions** workflow (`.github/workflows/ci.yml`) triggered automatically on Pull Requests and pushes to `dev` & `main`:
>
> 1️⃣ **`validate-compose`:** Copies `.env.example` $\rightarrow$ `.env` on the ephemeral runner (keeping real secrets safely out of Git!) and validates `docker compose config`.
> 2️⃣ **`backend-tests`:** Spins up a live **`mongo:7` service container** with a `mongosh` healthcheck right inside GitHub Actions so **all 10 `pytest` suites** (including end-to-end MongoDB API tests!) run in an isolated sandbox—zero impact on Atlas.
> 3️⃣ **`frontend-lint`:** Runs `npm ci`, `next lint`, and `next build` with dependency caching (`setup-node`).
> 4️⃣ **`docker-build`:** Uses `needs: [validate-compose, backend-tests, frontend-lint]` to build both Docker images only after all 3 parallel checks pass.
>
> Result: **`4/4` checks passing in ~3m 26s** on my PR into `dev`! Next up: adding an **Nginx** reverse proxy and deploying on AWS (`VPC`, `EC2`, `S3`) with **Terraform**.
>
> #DevOps #GitHubActions #CICD #Docker #MongoDB #CloudEngineering #LearningInPublic #Fresher

---

## 7. Resume Bullet Points & Interview Q&A (DevOps Fresher)

### Resume Bullets (Honest & Current)
- Containerized and orchestrated a 4-service **TradeDoc AI** platform (**Next.js 15**, **FastAPI**, **MongoDB 7**, and **Nginx** reverse proxy) from scratch using `Dockerfile`s, `nginx/default.conf` (port `80` same-origin routing + `50M` upload support), and `docker-compose.yml` with custom bridge networking, persistent named volumes, `healthcheck`s, and `depends_on` (`service_healthy`) startup ordering.
- Built and verified dual CI pipelines: a multibranch Declarative **Jenkins** pipeline (`Jenkinsfile` with `pollSCM`, encrypted `credentials()`, parallel tests, branch-gated Docker Hub pushes) and a 4-job **GitHub Actions** workflow (`.github/workflows/ci.yml` with a live `mongo:7` service container, dependency caching, `needs:` gates, and `4/4` passing PR checks).
- Implemented Docker layer caching (3.9s–4.0s cached rebuilds), deterministic builds (`npm ci`), `.dockerignore` secret/context filtering, build-time `ARG`/`ENV` injection (`NEXT_PUBLIC_API_URL=""` behind Nginx), and runtime `--env-file` / `environment` overrides without baking credentials into images.
- Debugged real-world container, proxy, and CI issues via `docker logs`, `docker compose config`, and CI logs—resolving OS lockfile drift (`npm install --package-lock-only`), DNS `NXDOMAIN` failures, Docker tag `/` sanitization, missing gitignored `.env` files in CI, and Nginx/Dockerfile syntax errors.

### Unlock Next (Planned Cloud & GitOps)
- Provisioned AWS infrastructure (**VPC**, **EC2**, **S3**) using **Terraform** to host the containerized **TradeDoc AI** stack and offload uploaded documents to S3.

### Quick Interview Q&A Cheat Sheet
- **Q: Why `npm ci` instead of `npm install` in Docker?**  
  *A: `npm ci` installs exact versions from `package-lock.json`, deletes stale `node_modules`, runs faster without semver resolution, and fails fast if the lockfile is out of sync.*
- **Q: Why copy `package.json` before `COPY . .`?**  
  *A: Docker caches layers top-to-bottom. Installing dependencies before copying app code means code edits don't invalidate the dependency cache.*
- **Q: Difference between `ARG` and `ENV`?**  
  *A: `ARG` only exists during `docker build` (`--build-arg`), while `ENV` persists into the running container (`docker run -e`). Next.js `NEXT_PUBLIC_*` vars need both before `npm run build` so they get bundled into client JS.*
- **Q: Does `EXPOSE 3000` open a port on the host?**  
  *A: No, `EXPOSE` is metadata/documentation. `-p <host>:<container>` actually publishes the port to the host.*
- **Q: Difference between GitHub Webhook (`githubPush`) and `pollSCM` in Jenkins?**  
  *A: Webhook is push-based (GitHub notifies Jenkins immediately on commit/PR, requires a public URL like EC2); `pollSCM` is pull-based (Jenkins checks GitHub on a cron schedule like every 5 minutes, works behind local firewalls).*
- **Q: How does Jenkins run `docker build` inside a Docker container?**  
  *A: By mounting `/var/run/docker.sock` (**Docker-outside-of-Docker**) and installing the `docker` CLI inside Jenkins so Jenkins sends commands to the host's Docker daemon.*
- **Q: How do `jobs` in GitHub Actions differ from `stages` in Jenkins?**  
  *A: GitHub Actions `jobs:` run **in parallel** on separate fresh cloud VMs by default (use `needs:` to make one wait), while Jenkins `stages:` run **one after another** unless wrapped in `parallel {}`.*
- **Q: How did you run MongoDB integration tests in GitHub Actions without risking your Atlas DB or leaking `.env`?**  
  *A: Used `services: mongodb: image: mongo:7` with a `mongosh` healthcheck to spin up an isolated test DB on `localhost:27017`, and copied `.env.example` $\rightarrow$ `.env` during Compose checks.*
- **Q: Why put Nginx in front of Next.js and FastAPI, and why set `NEXT_PUBLIC_API_URL=""`?**  
  *A: Nginx acts as a single port-`80` entry point routing `/` to `frontend:3000` and `/api/` + `/health` to `backend:8000` (with `client_max_body_size 50M;` for PDFs). Setting `NEXT_PUBLIC_API_URL=""` makes browser requests use relative `/api/v1/...` paths on the same origin—eliminating CORS issues and working across `localhost` and cloud EC2 IPs without rebuilding.*
