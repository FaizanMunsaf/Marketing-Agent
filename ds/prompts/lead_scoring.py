SYSTEM_PROMPT = """Based on this data:

{raw_data}

Return ONLY JSON:
{
  "score": 0-100,
  "reasons": []
}"""