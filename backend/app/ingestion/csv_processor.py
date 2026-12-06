import pandas as pd
import csv

from io import BytesIO, StringIO


def process_csv(file_content: bytes):
    """
    Read and validate an uploaded CSV file.

    Returns:
        df: Processed Pandas DataFrame
        report: Data quality and schema information
    """

    if not isinstance(file_content, bytes):
        raise ValueError("CSV content must be provided as bytes.")

    if not file_content:
        raise ValueError("CSV file is empty.")

    # Validate original CSV headers before Pandas modifies them
    try:
        decoded_content = file_content.decode("utf-8-sig")

        reader = csv.reader(
            StringIO(decoded_content),
            strict=True
        )

        headers = next(reader, None)

        if not headers:
            raise ValueError("CSV file contains no headers.")

        headers = [str(name).strip() for name in headers]

        if any(not name for name in headers):
            raise ValueError("CSV contains empty column names.")

        if len(headers) != len(set(headers)):
            raise ValueError("CSV contains duplicate column names.")

    except UnicodeDecodeError:
        raise ValueError(
            "Unable to decode CSV. Please upload a UTF-8 encoded file."
        )
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV headers: {exc}")

    # Read CSV using Pandas
    try:
        df = pd.read_csv(
            BytesIO(file_content),
            low_memory=False,
            encoding="utf-8-sig",
        )

    except pd.errors.EmptyDataError:
        raise ValueError("CSV file contains no data or headers.")

    except pd.errors.ParserError as exc:
        raise ValueError(f"Invalid CSV format: {exc}")

    except Exception as exc:
        raise ValueError(f"Unable to read CSV: {exc}")

    # Normalize column names
    df.columns = [str(column).strip() for column in df.columns]

    if len(df.columns) != len(headers):
        raise ValueError("CSV header and data column counts do not match.")

    if df.empty:
        raise ValueError("CSV file contains no data rows.")

    # Schema information
    schema = []

    for column in df.columns:
        schema.append({
            "column_name": column,
            "data_type": str(df[column].dtype),
            "null_count": int(df[column].isna().sum()),
            "unique_values": int(df[column].nunique()),
            "is_numeric": bool(
                pd.api.types.is_numeric_dtype(df[column])
            ),
            "is_datetime": bool(
                pd.api.types.is_datetime64_any_dtype(df[column])
            ),
        })

    # Data quality report
    report = {
        "total_rows": int(len(df)),
        "total_columns": int(len(df.columns)),
        "duplicate_rows": int(df.duplicated().sum()),
        "missing_values": int(df.isna().sum().sum()),
        "duplicate_columns": [],
        "columns": schema,
    }

    return df, report
