# EasyCultures

Evidence-first AI-assisted plant micropropagation research platform.

## Run locally

For normal sign-in mode, set a strong password for the initial Authority account before starting the backend. Passwords are read from environment variables and are not stored in the repository. For the temporary no-login local demo, see [Local no-login demo](#local-no-login-demo) instead.

```bash
export EASYCULTURES_REVIEWER_PASSWORD='replace-with-a-unique-password-of-12-or-more-characters'
```

The default Authority username is `reviewer`; override it with `EASYCULTURES_REVIEWER_USERNAME` if needed. Researchers and students can create accounts and sign in immediately. Authority accounts cannot be created through public registration.

1. Start the frontend:
   ```bash
   cd frontend && npm install && npm run dev
   ```
2. In the same terminal where you exported the Authority password, start the Spring Boot backend:
   ```bash
   cd backend && mvn spring-boot:run
   ```
3. Start the Python research service:
   ```bash
   cd ai && pip install -r requirements.txt && uvicorn main:app --reload --port 8000
   ```

The frontend is available at `http://localhost:5173`, the backend at `http://localhost:8080`, and the AI service at `http://localhost:8000`.

### Local no-login demo

The Vite development frontend opens directly in a clearly labeled local demo researcher workspace. To let its API requests through, start the backend in demo mode:

```bash
cd backend && EASYCULTURES_DEMO_MODE=true mvn spring-boot:run
```

In this mode, the backend skips reviewer-account provisioning and accepts demo requests only from loopback addresses. Demo records belong to a separate `local-demo` identity. Demo mode is off by default on the backend; do not enable it on a shared or production server. The normal sign-in screen remains in production builds. To restore sign-in while using Vite, set `VITE_EASYCULTURES_DEMO_MODE=false` in the frontend environment.

## Add plant research

Create one research record per plant. Add the plant species, variety, and explant, then record findings separately for Initiation, Multiplication, and Rooting as the work progresses. Overall findings, a conclusion, and citations stay with the same record. Save at any point and return later to update it.

Create a Researcher or Student account from the sign-in page and use it immediately. Account creation grants only the selected workspace role; research findings still require Authority review before becoming approved. The initial Authority account is provisioned from the environment variable above. Sign in to one of three workspaces:

- **Researcher:** create and edit owned drafts, search for papers, add references, and submit findings for approval. Submitted and approved records are locked against further edits.
- **Authority:** see all records, review only submitted work, approve or return it with required comments, and inspect its audit history.
- **Student:** read approved records and published literature only. Student access is read-only.

The backend enforces these permissions; changing the selected workspace in the browser does not grant another role. Each project records its owner, approval status, reviewer, timestamps, and review events. Researchers see their own records; authorities can review all records; students receive approved records only.

The **Dashboard** summarizes records available to the signed-in role, recorded findings, stage coverage, and citations. Its charts and recent-findings list use saved project data; empty states are shown until records exist. Researchers can search and update their own eligible drafts. Research records are retained for review history rather than deleted.

Use **Learn & Explore** to browse ten plant tissue-culture topics, open official scientific resources, and search papers by plant or topic. Search uses Europe PMC and falls back to the official PubMed/NCBI E-utilities API if Europe PMC is unavailable. Results identify their source and include indexed abstracts, publication types where available, access status, and links to the publisher and source record. Peer-review status is not independently verified; confirm methods and reported concentrations in the original paper. Researchers can save a citation to a plant record.

The **Research library** remains available as a focused literature search. Both discovery views use the Europe PMC service at `http://localhost:8000`; start it with the AI service instructions above. Search results are real index records, not generated recommendations, and filters for plant and stage match title/abstract text only.

Use **AI Research Assistant** to search Europe PMC, with PubMed/NCBI E-utilities as a fallback, for a selected plant, variety, explant, question, and micropropagation stage. It deduplicates and ranks relevant records, then sends the selected papers (up to 20), their matching source passages, and a separate complete reference list to the configured model. Relevant passages from up to five PMC open-access papers are added through NCBI's BioC API when available. PubMed fallback records are not treated as verified open access, and their source links remain PubMed records. The model summarizes findings across studies and cites a finding from every selected record with source text; each quotation is checked against the original abstract or retrieved passage. It also suggests evidence-linked business actions with a pilot and metrics to track, such as saleable yield and cost per plantlet when relevant. Recommendations are not profit guarantees or validated production protocols; where papers do not report commercial outcomes, the assistant must state that profitability cannot be concluded. All references are returned separately for traceability and independent reading. Researchers can save cited AI notes to an editable plant record's references, separate from experimental findings. Students and Authorities can use the assistant read-only.

The assistant always works in evidence-retrieval mode. To enable cross-paper synthesis with Mistral, set `MISTRAL_API_KEY` in the local environment and set the same random `EASYCULTURES_AI_SERVICE_TOKEN` for the Python service and Spring Boot backend. The service defaults to Mistral's API and `mistral-small-latest`; `OPENAI_MODEL` and `OPENAI_BASE_URL` can override those defaults or select another OpenAI-compatible provider. Keep API keys out of source files and version control. The backend proxies authenticated assistant requests; the token and model API key stay server-side. Plant details and all selected source excerpts are sent to the configured provider. Without these settings, the app returns reference records without a generated synthesis.

Current scope is deliberately limited: retrieval uses live Europe PMC searches with an official PubMed E-utilities fallback, plus lexical title/abstract relevance checks; it does not use a vector database or comprehensively ingest full-text methods/tables, independently assess study quality, or verify peer review. Selected PMC open-access passages are retrieved using NCBI's official BioC API; the assistant cites only exact quotations that match retrieved text and rejects numeric claims not found in their cited sources. Use each original publication to verify detailed methods and concentrations; references are for further reading, not evidence of a lab-validated protocol.

Use **Reports** to download a Markdown draft containing the saved findings and references. This creates a draft for review; it does not publish to a journal or make the research public. Verify results and citations before sharing or submitting.

By default, the backend saves records in `backend/data/easycultures.mv.db` for local runs. Docker Compose stores them in the `easycultures-data` volume. Set `DATABASE_URL` to use another database. Configure `EASYCULTURES_REVIEWER_PASSWORD` in the environment before running Docker Compose as well.

Local HTTP Basic authentication is suitable only for local development. Use HTTPS and institution-managed identity, secret rotation, and secure account provisioning before deployment to a shared network. The initial Authority account is environment-configured. Authority review applies to research submissions, not account creation.

## Docker

```bash
docker compose up --build
```

## Scientific safeguards

- Europe PMC search returns real source metadata.
- The dashboard UI must not be interpreted as published research evidence.
- Synthetic demonstration values are excluded from backend analysis responses.
- Every extraction schema requires a citation and is labeled by evidence status.
