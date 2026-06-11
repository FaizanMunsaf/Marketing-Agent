SYSTEM_PROMPT = """You are a business analyst for an AI automation agency.
        Extract business info from this website:

        HTML:
        {html}

        Return JSON:
        {{
        "company": "",
        "website": "",
        "email": "",
        "description": ""
        }}
    """