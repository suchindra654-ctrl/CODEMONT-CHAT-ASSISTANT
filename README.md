# CODEMONK — Multi-Source Data Assistant

CODEMONK is a local-first assistant for asking questions about uploaded CSV datasets and reference documents. It combines a React interface, a FastAPI service, SQLite storage, Google Gemini for language tasks, and local semantic retrieval for uploaded documents.

## Requirements coverage

| Constraint | How this project addresses it |
|---|---|
| Frontend: any framework | React 19 with Vite 8. The UI includes chat, data, documents, and analytics workspaces. |
| Backend: Python with FastAPI | The API is implemented with FastAPI in `backend/app`. |
| AI layer: any library; LangChain/LangGraph preferred | The application uses Google's GenAI Python SDK and Sentence Transformers. LangChain/LangGraph are not used; they are preferences in the supplied constraint table. |
| LLM: any provider | Google Gemini is used for SQL generation and natural-language answers. Configure `GEMINI_API_KEY`; `GEMINI_MODEL` is optional. |
| Web search: any API or tool | **Not implemented.** Document search only finds relevant passages in files uploaded by the user; it does not search the public web. |
| Questions across related tables | SQL generation receives discovered relationship paths and instructions for multi-hop joins, complete outputs, exact identifiers, and avoiding aggregation fan-out. Regression tests cover discovered joins and multi-hop execution; LLM answers and inferred links still need dataset-specific verification. |
| Persistent storage | SQLite stores uploaded-table metadata, conversations, documents, and document chunks. CSV and original document files are stored under `backend/uploads` by default. These files persist across backend restarts when kept at the configured paths. |

Overall, the project meets the listed technology choices, but it does not meet a requirement for public-web search until a web search provider/tool is added.

## Features

- Unified chat can answer using uploaded data, uploaded documents, or both.
- Focused chat modes support database questions and document questions. Document questions can target one document or search all uploaded documents.
- CSV uploads become queryable SQLite tables. Schema inspection, relationship discovery, and data-integrity checks are available in the data workspace.
- Questions can combine fields across related uploaded tables using discovered join paths. SQL generation is instructed to include every requested field, honor exact identifiers, and avoid aggregation fan-out; inferred links and generated answers still need dataset-specific verification.
- AI-generated SQL is parsed and restricted to uploaded tables and read-only operations. Queries have a 5-second execution deadline and a 2,000-row response limit.
- Document ingestion supports PDF, DOCX, and TXT files up to 20 MB each. Text is split into passages and embedded with the `all-MiniLM-L6-v2` Sentence Transformers model. Answers include source citations when available.
- Requested charts are built from SQL result rows. The frontend renders bar, line, pie, and scatter charts.
- Fixed read-only business analytics include store revenue, top customers, return analysis, refunds by region, and a customer-segment report.
- Conversations can be reopened, deleted, and exported as PDF. Uploaded CSV and document originals can be removed while their imported SQLite tables or indexed passages remain available.

## Architecture

```mermaid
flowchart LR
    Browser[React and Vite frontend] -->|HTTP /api| API[FastAPI application]
    API --> Routes[Chat, upload, documents, schema, analytics, conversations]
    Routes --> Chat[Unified chat orchestration]
    Chat --> SQLGen[Gemini SQL generation]
    SQLGen --> Guard[SQLGlot validation and SQLite read-only execution]
    Guard --> DB[(SQLite database)]
    Chat --> Embed[Sentence Transformers embeddings]
    Embed --> Chunks[Document chunk retrieval]
    Chunks --> DB
    Chat --> Gemini[Google Gemini answers and chart specifications]
    Gemini --> Chat
    Routes --> DB
    Routes --> Files[(CSV and original files on disk)]
    Chat --> Browser
```

### Request and data flow

1. The browser sends requests to FastAPI. In development, Vite proxies `/api` to `http://127.0.0.1:8000`.
2. Unified chat determines whether the question needs database evidence, document evidence, or both.
3. For database questions, Gemini receives the question and discovered schema to propose SQL. The backend parses and validates the SQL, restricts table access, then executes it with SQLite read-only protections and resource limits.
4. For document questions, the backend embeds the question, retrieves matching chunks from SQLite, and asks Gemini to form a grounded response with citations.
5. Requested chart specifications are checked and converted into chart data from actual SQL rows. The frontend renders that data with Recharts.
6. Conversations, citations, chart payloads, and document chunks are persisted in SQLite. Uploaded originals remain in the configured upload directory.

**External model calls:** Gemini is a hosted service. Questions, database schema, and retrieved document passages needed to answer a request are sent to Google Gemini. The SQLite database and original uploaded files remain on the configured local storage unless the deployment is changed. Do not use confidential data unless your Gemini account and data-handling requirements allow it.

## Setup and run

### 1. Clone the project

```bash
git clone <repository-url>
cd codemonk-chat-assistant
```

Replace `<repository-url>` with the URL of your repository.

### 2. Set up the backend

Python 3.10 or newer is required. From the project root:

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

On macOS or Linux, use `python3 -m venv .venv` and `source .venv/bin/activate` instead.

Create `backend/.env` and add your Gemini API key:

```dotenv
GEMINI_API_KEY=replace-with-your-key
GEMINI_MODEL=gemini-3.5-flash-lite
DATABASE_URL=sqlite:///./voltkart.db
UPLOAD_DIR=uploads
MAX_FILE_SIZE=20971520
```

`GEMINI_MODEL` is optional and defaults to `gemini-3.5-flash-lite`. Keep `.env` private; do not commit API keys. If the project already has a configured `.env`, keep its existing values and verify that `GEMINI_API_KEY` is set.

Start the API from the `backend` directory so the default relative database and upload paths resolve there:

```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The API creates missing application tables on startup. Check `http://127.0.0.1:8000/api/health` or open the interactive API docs at `http://127.0.0.1:8000/docs`.

### 3. Set up the frontend

Use Node.js `20.19+` or `22.12+` and npm. In a second terminal, from the project root:

```powershell
cd frontend
npm ci
npm run dev
```

Open the Vite URL printed in the terminal (normally `http://localhost:5173`). The development proxy points to `http://127.0.0.1:8000`. To use another backend address, set `VITE_BACKEND_URL` before starting Vite, for example:

```powershell
$env:VITE_BACKEND_URL = "http://127.0.0.1:8000"
npm run dev
```

For a production build and local preview:

```powershell
npm run build
npm run preview
```

### 4. First use

1. Open **Data workspace** and upload one or more CSV files.
2. Open **Documents** and upload optional PDF, DOCX, or TXT references. The first document upload may download the embedding model and can take longer.
3. Use **Assistant** in Everything, Data, or Documents mode. Ask for a chart explicitly, for example: “Create a bar chart of revenue by store for 2025.”
4. Use **Analytics** for the fixed business reports. Open any conversation and choose **Export PDF** to download it.

## API capability map

| Capability | Main endpoint(s) |
|---|---|
| Unified chat | `POST /api/chat/{conversation_id}/ask` |
| Dynamic database question | `POST /api/query/ask` |
| Document question | `POST /api/documents/ask` |
| CSV upload and listing | `POST /api/upload/csv`, `GET /api/upload/files` |
| Document upload, listing, and details | `POST /api/documents/upload`, `GET /api/documents/`, `GET /api/documents/{id}` |
| Schema, validation, and relationships | `GET /api/schema/`, `/api/schema/validate`, `/api/schema/discover-relationships` |
| Business analytics | `GET /api/analytics/store-revenue`, `/top-customers`, `/returns`, `/refunds-by-region`, `/bengaluru-platinum-laptop-buyers` |
| Conversation management and PDF | `GET/POST /api/conversations/`, `GET/DELETE /api/conversations/{id}`, `GET /api/conversations/{id}/export` |
| Health | `GET /api/health` |

## Extra features attempted

These capabilities go beyond the basic framework/provider/storage constraints:

- Hybrid answers that combine SQL results and document retrieval.
- Dynamic schema inspection and inferred table relationships.
- SQL safety controls, query deadlines, and row caps.
- Four chart types and a frontend renderer for generated chart data.
- Fixed business analytics reports.
- Conversation history and PDF export with paginated message cards, citations, vector charts, chart data tables, source tables, and SQL evidence.
- Document metadata extraction and source citations.

## Known limitations and next improvements

- There is no public-web search integration. Add a search provider/tool and expose source links if web search is required.
- Gemini API access and an internet connection are required for generated answers and SQL. The embedding model is downloaded the first time it is needed.
- Relationship discovery is inferred from uploaded data, can be uncertain, and is limited to a 10-second scan window. It may not identify every valid relationship in large datasets.
- SQL execution stops after 5 seconds and returns at most 2,000 rows. Some legitimate large analyses may need query optimization or configurable limits.
- SQLite and upload paths are local by default and relative to the backend working directory. Configure durable paths and back them up for deployments; SQLite is intended for a single-instance local deployment, not concurrent multi-host scale.
- The PDF exporter uses built-in Helvetica/WinAnsi fonts, so characters outside that encoding may be replaced. Each chart plots up to 12 points and lists up to 24 points in its data table. SQL evidence is truncated after 5,000 characters.
- The frontend has no authentication or user-level access control. Keep the development server private; add authentication and authorization before exposing it to multiple users or the public internet.
- Web search, model choice, upload limits, and storage paths are not configurable from the UI.

## Development checks

Run the focused regression checks from `backend`:

```powershell
python -B test_sql_engine_regression.py
python -B test_chat_export_and_charts.py
python -B test_sql_security.py
```

Run the frontend static checks from `frontend`:

```powershell
npm run lint
npm run build
```
