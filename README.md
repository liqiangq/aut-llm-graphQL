# AUT Chat University Data

AUT Chat is a small GraphQL-style LLM data assistant for university enrolment analytics. A user asks a natural-language question, the backend generates safe SQL, queries a SQLite analytics table, and returns structured rows plus a chart specification to the React frontend.

The implementation is intentionally pragmatic: GraphQL is the main frontend API, REST endpoints are kept for simple health checks and direct chat testing, and the app can run without an LLM key by using local fallback SQL rules.

## What The App Does

- Loads TSV course/enrolment data into a SQLite table called `enrolment_summary`
- Exposes a GraphQL `ask(question: String!)` resolver for natural-language analytics
- Uses OpenRouter with the OpenAI SDK format when `OPENROUTER_API_KEY` is configured
- Falls back to deterministic local SQL generation when no LLM key is available
- Validates generated SQL so only safe `SELECT` queries against `enrolment_summary` can run
- Returns dynamic result columns, row data, generated SQL, notes, and chart metadata
- Provides a React/Vite UI with sample questions, chart rendering, SQL display, and table output
- Serves the built frontend from FastAPI for single-service deployment

## Architecture

```text
React frontend
  -> POST /graphql
     -> Strawberry GraphQL resolver
        -> LLM SQL generation or local fallback
        -> SQL validation
        -> SQLite query
        -> rows + chart spec + generated SQL

TSV data
  -> backend/database.py
     -> SQLite enrolment_summary
```

The key orchestration code lives in:

```text
backend/main.py       FastAPI app, REST routes, GraphQL schema, static frontend serving
backend/database.py   TSV loading, SQLite setup, metadata, query execution
backend/llm.py        OpenRouter SQL generation and local fallback rules
backend/sql_guard.py  SELECT-only SQL validation and limit handling
frontend/src/App.jsx  GraphQL calls, UI state, chart/table rendering
```

## Tech Stack

- Frontend: React 19, Vite 4, Recharts, Lucide React
- Backend: FastAPI, Strawberry GraphQL, Pydantic
- LLM: OpenRouter via the OpenAI Python SDK
- Database: SQLite
- Deployment: Render single web service

Vite is pinned to version 4 so the frontend can build on Node 16 as well as newer Node versions.

## Data Model

The loader reads the source files from the repository `data/` directory:

```text
data/course.tsv
data/section.tsv
data/term.tsv
data/department.tsv
data/student_cap.tsv
```

It creates this analytics table:

```text
enrolment_summary
```

Main columns:

```text
year
semester
term_code
division
faculty
department
dept_code
programme
course_code
course_title
student_category
student_origin
section_status
delivery_code
section_capacity
category_capacity
enrolled
```

Join logic:

```text
student_cap.section_id -> section.section_id
section.course_code -> course.course_code
course.dept_code -> department.dept_code
section.term_code -> term.term_code
```

The source dataset does not include domestic/international status. For the AUT scenario, `backend/database.py` adds a deterministic synthetic `student_origin` split:

- `Domestic`
- `International`

The split is repeatable and varies by programme, year, section, and category. It lowers the international ratio for 2020-2021 and recovers it from 2022 onward.

## Environment Variables

Backend variables:

```bash
OPENROUTER_API_KEY=your_openrouter_key_here
OPENROUTER_MODEL=openai/gpt-4o-mini
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
DATABASE_PATH=data.db
DATA_DIR=../data
```

Frontend variable:

```bash
VITE_API_BASE=http://localhost:8000
```

If `OPENROUTER_API_KEY` is missing, the backend still works and returns a note saying local fallback SQL was used.

## Run Locally

### Backend

From the repository root:

```bash
cd backend
python -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --port 8000
```

Open:

```text
http://localhost:8000/api/health
http://localhost:8000/api/metadata
http://localhost:8000/graphql
```

### Frontend

In a second terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open:

```text
http://localhost:5173
```

### Build Frontend For FastAPI Serving

```bash
cd frontend
npm run build
cd ../backend
uvicorn main:app --port 8000
```

When `frontend/dist` exists, `backend/main.py` serves the built React app from:

```text
http://localhost:8000
```

## API

### GraphQL

Endpoint:

```text
POST /graphql
```

Metadata query:

```graphql
query Metadata {
  metadata {
    rows
    totalEnrolled
    yearMin
    yearMax
    faculties
    programmes
    studentCategories
    studentOrigins
  }
}
```

Ask query:

```graphql
query Ask($question: String!) {
  ask(question: $question) {
    question
    sql
    columns
    rowsJson
    note
    chart {
      type
      x
      y
      series
    }
  }
}
```

Example variables:

```json
{
  "question": "Show domestic and international enrolments by year."
}
```

`rowsJson` is JSON text because SQL result columns are dynamic, while GraphQL needs typed fields.

### REST

Health:

```text
GET /api/health
```

Metadata:

```text
GET /api/metadata
```

Chat:

```text
POST /api/chat
```

Request:

```json
{
  "question": "Which programmes had the most students?"
}
```

Response shape:

```json
{
  "question": "Which programmes had the most students?",
  "sql": "SELECT programme, SUM(enrolled) AS total_students FROM enrolment_summary GROUP BY programme ORDER BY total_students DESC LIMIT 10",
  "columns": ["programme", "total_students"],
  "rows": [
    {
      "programme": "Economics",
      "total_students": 12345
    }
  ],
  "chart": {
    "type": "bar",
    "x": "programme",
    "y": "total_students",
    "series": null
  },
  "note": null
}
```

## Example Questions

```text
How many international students were in the Economics programme by year for the last 5 years?
Show domestic and international enrolments by year.
Show enrolments by faculty.
Which programmes had the most students?
Show Computer Science enrolments by year.
Show enrolments by student category.
How many Business students were there by year?
```

Business questions are mapped to `Economics` because the dataset has Economics but no direct Business programme.

## SQL Safety

`backend/sql_guard.py` applies these controls before executing SQL:

- Query must start with `SELECT`
- Query must read from `enrolment_summary`
- Multiple SQL statements are blocked
- SQL comments are blocked
- Dangerous keywords are blocked, including `DROP`, `DELETE`, `UPDATE`, `INSERT`, `ALTER`, `CREATE`, `ATTACH`, `DETACH`, `PRAGMA`, `REPLACE`, and `VACUUM`
- Non-aggregated queries get a default `LIMIT 100`

These checks are not a full SQL parser, but they are appropriate for this MVP and keep the LLM path constrained.

## Deployment

The repository includes `render.yaml` for Render.

Render build command:

```bash
pip install -r backend/requirements.txt && cd frontend && npm install && npm run build
```

Render start command:

```bash
cd backend && uvicorn main:app --host 0.0.0.0 --port $PORT
```

Set this secret manually in Render:

```text
OPENROUTER_API_KEY
```

The app also works without that secret by using local SQL fallback rules.

## Production Improvements

For a production version, the next upgrades would be:

- Authentication and role-based access control
- Read-only database credentials
- SQL parser-based validation
- Approved semantic metrics and dimensions
- Query timeout and stricter row limits
- Audit logging for questions, generated SQL, and user identity
- Rate limiting
- Monitoring and tracing
- Secret management
- Automated tests and CI/CD
- Separate dev, test, and production environments
