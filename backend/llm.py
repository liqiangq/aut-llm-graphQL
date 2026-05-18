import os
import re
from dataclasses import dataclass


SYSTEM_PROMPT = """
You generate safe SQLite SELECT queries for AUT Chat.

Use only this table:
enrolment_summary(
  year INTEGER,
  semester TEXT,
  faculty TEXT,
  department TEXT,
  programme TEXT,
  course_code TEXT,
  course_title TEXT,
  student_category TEXT,
  student_origin TEXT,
  section_status TEXT,
  delivery_code TEXT,
  section_capacity INTEGER,
  category_capacity INTEGER,
  enrolled INTEGER
)

Rules:
- Return SQL only, no markdown.
- Query only enrolment_summary.
- Use SUM(enrolled) for student counts.
- Prefer GROUP BY when the user asks "by year", "by faculty", "by programme", "by category", or "by origin".
- Use student_origin values 'Domestic' and 'International'.
- For Business questions, map Business to programme = 'Economics' because the source dataset has Economics but no Business programme.
- For recent years or last five years, filter year >= (SELECT MAX(year) - 4 FROM enrolment_summary).
- Keep results ordered by the grouping dimension or count descending when asking for top programmes.
"""


@dataclass
class SqlGeneration:
    sql: str
    note: str | None = None


def generate_sql(question: str) -> SqlGeneration:
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        fallback = generate_fallback_sql(question)
        return SqlGeneration(fallback, "Used local rule-based SQL because OPENROUTER_API_KEY is not set.")

    try:
        from openai import OpenAI

        client = OpenAI(
            base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
            api_key=api_key,
        )
        completion = client.chat.completions.create(
            model=os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini"),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question},
            ],
            temperature=0,
        )
        sql = completion.choices[0].message.content or ""
        return SqlGeneration(sql)
    except Exception as exc:
        fallback = generate_fallback_sql(question)
        return SqlGeneration(fallback, f"LLM call failed, so local fallback SQL was used: {exc}")


def generate_fallback_sql(question: str) -> str:
    q = question.lower()
    filters: list[str] = []

    both_origins = "domestic and international" in q or "international and domestic" in q
    if "international" in q and not both_origins:
        filters.append("student_origin = 'International'")
    elif "domestic" in q and not both_origins:
        filters.append("student_origin = 'Domestic'")

    programme = _programme_filter(q)
    if programme:
        filters.append(f"programme = '{programme}'")

    if "last 5" in q or "last five" in q or "recent" in q:
        filters.append("year >= (SELECT MAX(year) - 4 FROM enrolment_summary)")
    else:
        explicit_year = re.search(r"\b(20\d{2})\b", q)
        if explicit_year:
            filters.append(f"year = {explicit_year.group(1)}")

    where_clause = f"WHERE {' AND '.join(filters)}" if filters else ""

    if "category" in q or "freshman" in q or "sophomore" in q or "junior" in q or "senior" in q:
        return f"""
            SELECT student_category, SUM(enrolled) AS total_students
            FROM enrolment_summary
            {where_clause}
            GROUP BY student_category
            ORDER BY total_students DESC
        """

    if "faculty" in q or "division" in q:
        return f"""
            SELECT faculty, SUM(enrolled) AS total_students
            FROM enrolment_summary
            {where_clause}
            GROUP BY faculty
            ORDER BY total_students DESC
        """

    if "programme" in q or "program" in q or "most students" in q or "top" in q:
        return f"""
            SELECT programme, SUM(enrolled) AS total_students
            FROM enrolment_summary
            {where_clause}
            GROUP BY programme
            ORDER BY total_students DESC
            LIMIT 10
        """

    if both_origins or "origin" in q:
        return f"""
            SELECT year, student_origin, SUM(enrolled) AS total_students
            FROM enrolment_summary
            {where_clause}
            GROUP BY year, student_origin
            ORDER BY year, student_origin
        """

    if "year" in q or "trend" in q or "over time" in q:
        return f"""
            SELECT year, SUM(enrolled) AS total_students
            FROM enrolment_summary
            {where_clause}
            GROUP BY year
            ORDER BY year
        """

    return f"""
        SELECT year, faculty, programme, student_origin, SUM(enrolled) AS total_students
        FROM enrolment_summary
        {where_clause}
        GROUP BY year, faculty, programme, student_origin
        ORDER BY year DESC, total_students DESC
        LIMIT 50
    """


def _programme_filter(question: str) -> str | None:
    programme_aliases = {
        "business": "Economics",
        "economics": "Economics",
        "computer science": "Computer Science",
        "computing": "Computer Science",
        "biology": "Biology",
        "english": "English",
        "psychology": "Psychological and Brain Sciences",
        "math": "Mathematics",
        "mathematics": "Mathematics",
    }
    for alias, programme in programme_aliases.items():
        if alias in question:
            return programme
    return None
