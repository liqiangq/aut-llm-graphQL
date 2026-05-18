from pathlib import Path
from typing import Any

import strawberry
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from strawberry.fastapi import GraphQLRouter

try:
    from .database import get_metadata, init_db, run_query
    from .llm import generate_sql
    from .sql_guard import SqlValidationError, validate_select_sql
except ImportError:
    from database import get_metadata, init_db, run_query
    from llm import generate_sql
    from sql_guard import SqlValidationError, validate_select_sql


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


class ChartSpec(BaseModel):
    type: str
    x: str | None = None
    y: str | None = None
    series: str | None = None


class ChatResponse(BaseModel):
    question: str
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    chart: ChartSpec
    note: str | None = None


def answer_question(question: str) -> ChatResponse:
    generated = generate_sql(question)
    try:
        sql = validate_select_sql(generated.sql)
        columns, rows = run_query(sql)
    except SqlValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Query failed: {exc}") from exc

    return ChatResponse(
        question=question,
        sql=sql,
        columns=columns,
        rows=rows,
        chart=infer_chart(columns),
        note=generated.note,
    )


def infer_chart(columns: list[str]) -> ChartSpec:
    numeric_candidates = [
        column
        for column in columns
        if column.lower() in {"total_students", "enrolled", "count", "section_capacity", "category_capacity"}
        or column.lower().startswith(("sum", "avg", "count"))
    ]
    y_column = numeric_candidates[0] if numeric_candidates else (columns[-1] if columns else None)

    if "year" in columns:
        series = next((column for column in columns if column not in {"year", y_column}), None)
        return ChartSpec(type="line" if not series else "bar", x="year", y=y_column, series=series)

    x_column = next((column for column in columns if column != y_column), None)
    return ChartSpec(type="bar", x=x_column, y=y_column)


app = FastAPI(title="AUT Chat University Data API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/metadata")
def metadata() -> dict:
    return get_metadata()


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    return answer_question(request.question)


@strawberry.type
class Chart:
    type: str
    x: str | None
    y: str | None
    series: str | None


@strawberry.type
class QueryResult:
    question: str
    sql: str
    columns: list[str]
    rows_json: str
    chart: Chart
    note: str | None


@strawberry.type
class Metadata:
    rows: int
    total_enrolled: int
    year_min: int
    year_max: int
    faculties: list[str]
    programmes: list[str]
    student_categories: list[str]
    student_origins: list[str]


@strawberry.type
class Query:
    @strawberry.field
    def metadata(self) -> Metadata:
        data = get_metadata()
        return Metadata(**data)

    @strawberry.field
    def ask(self, question: str) -> QueryResult:
        import json

        result = answer_question(question)
        return QueryResult(
            question=result.question,
            sql=result.sql,
            columns=result.columns,
            rows_json=json.dumps(result.rows),
            chart=Chart(
                type=result.chart.type,
                x=result.chart.x,
                y=result.chart.y,
                series=result.chart.series,
            ),
            note=result.note,
        )


schema = strawberry.Schema(Query)
app.include_router(GraphQLRouter(schema), prefix="/graphql")


frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
