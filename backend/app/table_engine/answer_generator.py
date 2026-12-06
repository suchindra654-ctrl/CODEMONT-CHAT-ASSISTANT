
import json

from app.core.gemini_client import generate_gemini_response


def generate_answer(question, explanation, sql, tables, result):

    evidence = {
        "question": question,
        "query_explanation": explanation,
        "executed_sql": sql,
        "source_tables": tables,
        "query_result": result
    }

    prompt = f"""
You are an AI data analyst.

Answer the user's question using ONLY the supplied
database query evidence.

EVIDENCE:
{json.dumps(evidence, indent=2, default=str)}

RULES:
1. Use only facts present in the query result.
2. Never invent values, names, dates or calculations.
3. If the result is empty, clearly say no matching records
   were found.
4. Explain numerical results clearly.
5. Use Markdown tables when multiple rows are returned.
6. Do not claim that the result covers all records if the
   query has a LIMIT.
7. Do not invent business interpretations.
8. Keep the answer concise and direct.
9. Mention the source tables used.
10. Do not modify or invent SQL evidence.

Return only the answer text.
"""

    return generate_gemini_response(prompt)
