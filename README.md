# Cultures Made Easy

Evidence-first AI-assisted plant micropropagation research platform.

## Start the complete app

The easiest setup for a non-technical user is Docker Desktop. If `.env` does not already exist, copy `.env.example` to `.env`; do not overwrite an existing `.env`. Fill in:

- A unique Authority password of at least 12 characters.
- `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` for hosted [Apache-2.0 Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B) synthesis on Cloudflare Workers AI. Cloudflare's Free plan includes 10,000 Neurons per day. Create a Workers AI API token from the Workers AI dashboard's **Use REST API** page with **Workers AI - Read** and **Workers AI - Edit** permissions.
- `MISTRAL_API_KEY` is optional for Mistral primary synthesis.
- The service tries a local Ollama model first when synthesis needs a fallback. Install Ollama, download `qwen2.5vl:3b` (or set `SATQUERY_OLLAMA_MODEL` to an installed model), and keep Ollama running. Docker Desktop uses `http://host.docker.internal:11434` to reach Ollama on the host.
- `OLLAMA_API_KEY` is an optional hosted Ollama fallback key. Paste it only in the root `.env` next to `OLLAMA_API_KEY=`; the default hosted model is Apache-2.0 `gpt-oss:20b`. Ollama Cloud processes prompts remotely and may require a paid plan or usage credits.
- `HF_TOKEN` is an optional paid fallback; Hugging Face Inference Providers require available credits, so a token alone is not enough.
- `EASYCULTURES_AI_SERVICE_TOKEN`, generated with `openssl rand -hex 32`; the backend and AI service use the same value.

Then run:

```bash
docker compose up --build
```

Open `http://localhost:5173` when the services finish starting. The configured AI provider is tried first; on quota or availability errors, the service tries local Ollama before hosted Ollama, Cloudflare Workers AI, and Hugging Face fallbacks when configured. Local synthesis does not depend on hosted provider credits. Stop the app with `Ctrl+C`.

## Developer setup (manual)

The frontend opens at a sign-in screen. Choose Researcher or Authority; the backend verifies the account role and does not grant access based on the selection. Set a strong password for the initial Authority account before starting the backend. Passwords are read from environment variables and are not stored in the repository. For the temporary no-login local demo, see [Local no-login demo](#local-no-login-demo) instead.

```bash
export EASYCULTURES_REVIEWER_PASSWORD='replace-with-a-unique-password-of-12-or-more-characters'
```

The default initial Authority username is `reviewer`; override it with `EASYCULTURES_REVIEWER_USERNAME` if needed. Researchers can create accounts and sign in immediately. A person can request an Authority account from public registration, but an existing Authority must approve the request before it can sign in.

1. Start the frontend:
   ```bash
   cd frontend && npm install && npm run dev
   ```
2. In the same terminal where you exported the Authority password, start the Spring Boot backend:
   ```bash
   cd backend && mvn spring-boot:run
   ```
3. In a separate terminal, export the Cloudflare account details and shared AI service token, then start the Python research service. Mistral, Ollama Cloud, and Hugging Face credentials are optional:
   ```bash
   export CLOUDFLARE_ACCOUNT_ID='your-cloudflare-account-id'
   export CLOUDFLARE_API_TOKEN='your-workers-ai-api-token'
   export EASYCULTURES_AI_SERVICE_TOKEN='the-same-value-used-by-the-backend'
   cd ai && pip install -r requirements.txt && EASYCULTURES_LLM_PROVIDER=mistral uvicorn main:app --reload --port 8000
   ```

The frontend is available at `http://localhost:5173`, the backend at `http://localhost:8080`, and the AI service at `http://localhost:8000`.

### Local no-login demo

To open the Vite frontend directly in a clearly labeled local demo researcher workspace, start the frontend with the demo flag and the backend in demo mode:

```bash
cd frontend && VITE_EASYCULTURES_DEMO_MODE=true npm run dev
```

In another terminal:

```bash
cd backend && EASYCULTURES_DEMO_MODE=true mvn spring-boot:run
```

In this mode, the backend skips reviewer-account provisioning and accepts demo requests only from loopback addresses. Demo records belong to a separate `local-demo` identity. Demo mode is off by default on the backend; do not enable it on a shared or production server. Sign-in is the default in both development and production builds.

## Add plant research

Create one research record per plant. Add the plant species, variety, and explant, then record findings separately for Initiation, Multiplication, and Rooting as the work progresses. Overall findings, a conclusion, and citations stay with the same record. Save at any point and return later to update it.

Create a Researcher account from the sign-in page and use it immediately. Authority access can also be requested there; use a unique username, and an existing Authority must approve the request before the account becomes active. The initial Authority account is provisioned from the environment variable above. Sign in to one of two workspaces:

- **Researcher:** create and edit owned drafts, search for papers, add references, and submit findings for approval. Submitted and approved records are locked against further edits.
- **Authority:** see all records, review only submitted work, approve or return it with required comments, and inspect its audit history.

The backend enforces these permissions; changing the selected workspace in the browser does not grant another role. Each project records its owner, approval status, reviewer, timestamps, and review events. Researchers see their own records; Authorities can review all records.

The **Dashboard** summarizes records available to the signed-in role, recorded findings, stage coverage, and citations. Its charts and recent-findings list use saved project data; empty states are shown until records exist. Researchers can search and update their own eligible drafts. Research records are retained for review history rather than deleted.

Use **Learn & Explore** to browse ten plant tissue-culture topics, open official scientific resources, and search papers by plant or topic. Search uses Europe PMC and falls back to the official PubMed/NCBI E-utilities API if Europe PMC is unavailable. Results identify their source and include indexed abstracts, publication types where available, access status, and links to the publisher and source record. Peer-review status is not independently verified; confirm methods and reported concentrations in the original paper. Researchers can save a citation to a plant record.

The **Research library** remains available as a focused literature search. Both discovery views use the Europe PMC service at `http://localhost:8000`; start it with the AI service instructions above. Search results are real index records, not generated recommendations, and filters for plant and stage match title/abstract text only.

Use **AI Research Assistant** to search Europe PMC, with PubMed/NCBI E-utilities as a fallback, for a selected plant, variety, explant, question, and micropropagation stage. It deduplicates and ranks relevant records, then sends the top five papers, their matching source passages, and a separate complete reference list to the configured model. Relevant passages from PMC open-access papers are added through NCBI's BioC API when available. PubMed fallback records are not treated as verified open access, and their source links remain PubMed records. Results show the generated synthesis and next action first, followed by supporting evidence, the five highest-ranked relevant papers, and their bibliography at the bottom. The model summarizes findings across studies and cites a finding from every selected record with source text; each quotation is checked against the original abstract or retrieved passage. It also suggests evidence-linked business actions with a pilot and metrics to track, such as saleable yield and cost per plantlet when relevant. Recommendations are not profit guarantees or validated production protocols; where papers do not report commercial outcomes, the assistant must state that profitability cannot be concluded. All references are returned separately for traceability and independent reading. Researchers can save cited AI notes to an editable plant record's references, separate from experimental findings. Authorities can use the assistant read-only.

The assistant always works in evidence-retrieval mode. Mistral is the optional primary synthesis provider. If it is unavailable, the app uses Cloudflare Workers AI and the Apache-2.0 open-weight [Qwen3.8-27B](https://huggingface.co/Qwen/Qwen3.8-27B) model, covered by Cloudflare's 10,000-Neuron daily Free allocation. An optional Hugging Face fallback is also supported, but requires Inference Providers credits. No local model runtime or download is required. For a `COMPLETE` request, the answer is organized by initiation, multiplication, rooting, acclimatization, and overall evidence; stages not supported by retrieved papers are marked as evidence gaps. The answer cites retrieved passages, and the app verifies those quotations and numeric claims before displaying it. The app still connects to Europe PMC and PubMed/NCBI to retrieve literature.

Current scope is deliberately limited: retrieval uses live Europe PMC searches with an official PubMed E-utilities fallback, plus lexical title/abstract relevance checks; it does not use a vector database or comprehensively ingest full-text methods/tables, independently assess study quality, or verify peer review. Selected PMC open-access passages are retrieved using NCBI's official BioC API; the assistant cites only exact quotations that match retrieved text and rejects numeric claims not found in their cited sources. Use each original publication to verify detailed methods and concentrations; references are for further reading, not evidence of a lab-validated protocol.

Use **Reports** to download a Markdown draft containing the saved findings and references. This creates a draft for review; it does not publish to a journal or make the research public. Verify results and citations before sharing or submitting.

By default, the backend saves records in `backend/data/easycultures.mv.db` for local runs. Docker Compose stores them in the `easycultures-data` volume. Set `DATABASE_URL` to use another database. Configure `EASYCULTURES_REVIEWER_PASSWORD` in the environment before running Docker Compose as well.

Local HTTP Basic authentication is suitable only for local development. Use HTTPS and institution-managed identity, secret rotation, and secure account provisioning before deployment to a shared network. The initial Authority account is environment-configured. Authority review is required for both Authority access requests and research submissions.

## Docker

```bash
docker compose up --build
```

For the first run, if needed, copy `.env.example` to `.env`, fill in the required secrets listed above, and do not overwrite an existing `.env`. Docker Compose does not download or run a local LLM.

## Deploy to Railway

The project includes the frontend, Spring Boot backend, and Python research API. In Railway, create a project and import the repository's `docker-compose.yml`; no local model service or model volume is required. Keep services in the same Railway environment and attach a persistent volume to backend data.

Set these service variables in Railway; never upload or commit the local `.env`:

| Service | Variable | Value |
| --- | --- | --- |
| `frontend` | `BACKEND_URL` | `http://${{backend.RAILWAY_PRIVATE_DOMAIN}}:${{backend.PORT}}` |
| `frontend` | `AI_SERVICE_URL` | `http://${{ai.RAILWAY_PRIVATE_DOMAIN}}:${{ai.PORT}}` |
| `backend` | `EASYCULTURES_AI_SERVICE_URL` | `http://${{ai.RAILWAY_PRIVATE_DOMAIN}}:${{ai.PORT}}` |
| `backend` | `EASYCULTURES_AI_SERVICE_TOKEN` | Reference the matching secret set on `ai` |
| `backend` | `EASYCULTURES_REVIEWER_PASSWORD` | Set a new, unique password of 12–72 UTF-8 bytes |
| `ai` | `EASYCULTURES_AI_SERVICE_TOKEN` | Generate a long random secret; use the same value on `backend` |
| `ai` | `EASYCULTURES_LLM_PROVIDER` | `mistral` |
| `ai` | `OLLAMA_API_KEY` | Optional Ollama Cloud bearer key; keep it in `.env` or the secret manager |
| `ai` | `OLLAMA_BASE_URL` | `https://ollama.com/api` |
| `ai` | `OLLAMA_MODEL` | `gpt-oss:20b` |
| `ai` | `SATQUERY_OLLAMA_URL` | Local Ollama endpoint used for first-choice synthesis fallback |
| `ai` | `SATQUERY_OLLAMA_MODEL` | Local model; defaults to `qwen2.5vl:3b` |
| `ai` | `CLOUDFLARE_ACCOUNT_ID` | Cloudflare account ID for Workers AI |
| `ai` | `CLOUDFLARE_API_TOKEN` | Workers AI API token with Read and Edit permissions |
| `ai` | `CLOUDFLARE_MODEL` | Defaults to `@cf/qwen/qwen3.8-27b` |
| `ai` | `MISTRAL_API_KEY` | Optional Mistral primary API key |
| `ai` | `HF_TOKEN` | Optional Hugging Face fallback; requires credits |
| `ai` | `HF_MODELS` | `Qwen/Qwen4-35B-A3B:deepinfra,deepseek-ai/DeepSeek-V4.1-Flash-1214:deepinfra,mistralai/NemoChonk-Nano-95B-A7B-Preview:mistral` |
| `ai` | `HF_BASE_URL` | `https://router.huggingface.co/v1` |

Attach the imported `easycultures-data` volume to the backend at `/app/data`. Generate a public domain for `frontend` only; keep `backend` and `ai` private. The frontend routes `/api` and `/literature` through the private services. `.railwayignore` and the service Docker ignore files exclude local environment files, build output, and databases.

The deployment starts with an empty cloud database. Local research data is not included or transferred; migrate it separately only after choosing to move that data. Cloudflare Workers AI provides a free daily allocation of 10,000 Neurons; usage above that allowance requires a paid Workers plan. Ollama Cloud may require paid usage credits. Mistral and Hugging Face are optional providers. Literature retrieval can run without any model provider.

## Scientific safeguards

- Europe PMC search returns real source metadata.
- The dashboard UI must not be interpreted as published research evidence.
- Synthetic demonstration values are excluded from backend analysis responses.
- Every extraction schema requires a citation and is labeled by evidence status.
