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
- [ ] **CI/CD (`Jenkinsfile` / GitHub Actions)** — Automated lint, test, and Docker build/push pipeline on push
- [ ] **Cloud Infrastructure (`Terraform` on AWS)** — Provision VPC, Security Group, EC2 (to host Docker Compose), and S3 bucket (for uploaded PDFs)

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

---

## 5. GitHub `README.md` Section (Ready to Publish)

```markdown
## DevOps & Containerization

I am containerizing **TradeDoc AI** from scratch to establish a reproducible, production-ready deployment workflow:

### Architecture & Services
- **Frontend (`Next.js 15`, Port `3000`)**: Containerized with `node:20-alpine`, build-layer caching (`package*.json` copied before source), deterministic installs via `npm ci`, `.dockerignore` context filtering, and build-time `ARG`/`ENV` injection for `NEXT_PUBLIC_API_URL`.
- **Backend (`FastAPI`, Port `8000`)**: Containerized with `python:3.12-slim`, `poppler-utils` OS dependency, `requirements.txt` layer caching (`pip install --no-cache-dir`), `.dockerignore` secret exclusion, runtime `--env-file .env`, and exec-form `uvicorn` startup.
- **Orchestration (`docker-compose.yml`)**: Multi-container stack (`mongodb` `mongo:7`, `backend` FastAPI, `frontend` Next.js) wired on a `trade-doc-ntw` bridge network with named volumes (`tradedoc_mongo_data`, `tradedoc-backend_data`), `healthcheck`s, and `depends_on` (`condition: service_healthy`). *(GitHub Actions CI planned next.)*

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

---

## 7. Resume Bullet Points & Interview Q&A (DevOps Fresher)

### Resume Bullets (Honest & Current)
- Containerized and orchestrated a multi-service **TradeDoc AI** platform (**Next.js 15** with `node:20-alpine`, **FastAPI** with `python:3.12-slim`, and **MongoDB 7**) from scratch using `Dockerfile`s and `docker-compose.yml` with custom bridge networking, persistent named volumes, `healthcheck`s, and `depends_on` (`service_healthy`) startup ordering.
- Implemented Docker layer caching (3.9s–4.0s cached rebuilds), deterministic installs (`npm ci`), `.dockerignore` secret/context filtering, build-time `ARG`/`ENV` injection, and runtime `--env-file` / `environment` overrides without baking credentials into images.
- Debugged real-world container issues via `docker logs` and `docker compose config`—resolving OS lockfile drift (`npm install --package-lock-only`), external DNS `NXDOMAIN` failures, and YAML indentation errors.

### Unlock Next (Planned CI/CD & Cloud)
- Automated Docker image builds, linting, and backend API verification on every push using **Jenkins** / **GitHub Actions**.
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
