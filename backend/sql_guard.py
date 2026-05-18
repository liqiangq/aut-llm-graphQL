import re


DANGEROUS_KEYWORDS = {
    "alter",
    "attach",
    "create",
    "delete",
    "detach",
    "drop",
    "insert",
    "pragma",
    "replace",
    "update",
    "vacuum",
}


class SqlValidationError(ValueError):
    pass


def clean_sql(sql: str) -> str:
    cleaned = sql.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:sql)?", "", cleaned, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"```$", "", cleaned).strip()
    return cleaned.rstrip(";").strip()


def validate_select_sql(sql: str) -> str:
    cleaned = clean_sql(sql)
    lowered = cleaned.lower()

    if not lowered.startswith("select"):
        raise SqlValidationError("Only SELECT statements are allowed.")
    if ";" in cleaned:
        raise SqlValidationError("Multiple SQL statements are not allowed.")
    if "--" in cleaned or "/*" in cleaned or "*/" in cleaned:
        raise SqlValidationError("SQL comments are not allowed.")
    if re.search(r"\bfrom\s+enrolment_summary\b", lowered) is None:
        raise SqlValidationError("Queries must read from enrolment_summary.")

    tokens = set(re.findall(r"[a-z_]+", lowered))
    blocked = sorted(tokens.intersection(DANGEROUS_KEYWORDS))
    if blocked:
        raise SqlValidationError(f"Blocked SQL keyword: {blocked[0]}.")

    return add_limit_if_needed(cleaned)


def add_limit_if_needed(sql: str, limit: int = 100) -> str:
    lowered = sql.lower()
    has_limit = re.search(r"\blimit\b", lowered) is not None
    has_aggregation = any(token in lowered for token in [" count(", " sum(", " avg(", " min(", " max(", " group by "])
    if has_limit or has_aggregation:
        return sql
    return f"{sql} LIMIT {limit}"
