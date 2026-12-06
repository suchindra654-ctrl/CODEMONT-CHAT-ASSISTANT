
from typing import Any


SUPPORTED_CHART_TYPES = {
    "bar",
    "line",
    "pie",
    "scatter"
}


def _get_rows(query_result: dict) -> list:
    """Extract rows from the SQL execution result."""

    rows = query_result.get("rows", [])

    if not isinstance(rows, list):
        return []

    return rows


def _get_columns(query_result: dict) -> list:
    """Extract column names from the SQL execution result."""

    columns = query_result.get("columns", [])

    if not isinstance(columns, list):
        return []

    return columns


def build_chart_data(
    query_result: dict,
    chart_spec: dict
) -> dict | None:
    """
    Build chart data using actual SQL query results.

    chart_spec example:
    {
        "type": "bar",
        "x_column": "category",
        "y_column": "revenue",
        "title": "Revenue by Category",
        "x_label": "Category",
        "y_label": "Revenue"
    }
    """

    if not isinstance(query_result, dict):
        return None

    if not isinstance(chart_spec, dict):
        return None

    chart_type = chart_spec.get("type")

    if chart_type not in SUPPORTED_CHART_TYPES:
        return None

    columns = _get_columns(query_result)
    rows = _get_rows(query_result)

    if not columns or not rows:
        return None

    x_column = chart_spec.get("x_column")
    y_column = chart_spec.get("y_column")

    if x_column not in columns or y_column not in columns:
        return None

    labels = []
    values = []

    for row in rows:

        if not isinstance(row, dict):
            continue

        x_value = row.get(x_column)
        y_value = row.get(y_column)

        if x_value is None or y_value is None:
            continue

        try:
            numeric_value = round(float(y_value), 2)
        except (ValueError, TypeError):
            continue

        if chart_type != "scatter":
            labels.append(str(x_value))
            values.append(numeric_value)
        else:
            try:
                numeric_x = float(x_value)
            except (ValueError, TypeError):
                continue

            labels.append(numeric_x)
            values.append(numeric_value)

    if not values:
        return None

    if chart_type == "scatter":
        data = [
            {"x": x, "y": y}
            for x, y in zip(labels, values)
        ]
    else:
        data = [
            {"label": label, "value": value}
            for label, value in zip(labels, values)
        ]

    return {
        "type": chart_type,
        "title": chart_spec.get("title", "Data Visualization"),
        "x_column": x_column,
        "y_column": y_column,
        "x_label": chart_spec.get("x_label", x_column),
        "y_label": chart_spec.get("y_label", y_column),
        "data": data
    }
