# ==========================================================
# modules/sop.py
# PHARMA QA–GRADE SOP GENERATION MODULE
# ==========================================================

from ai_engine import answer_with_context


def generate_sop_html(process_description: str) -> str:
    """
    Generate a GMP-compliant, inspection-defensible SOP in HTML format
    based on a single free-text process description.

    This function is designed for FDA / EU GMP / WHO inspections.
    """

    prompt = f"""
You are a **PhD-level Pharmaceutical Quality Assurance professional**
with extensive experience authoring SOPs for FDA, EU GMP, WHO, and MHRA inspections.

You are drafting a **formal Standard Operating Procedure (SOP)** intended
to be used as a controlled GMP document.

RAW PROCESS DESCRIPTION (unstructured):
\"\"\"
{process_description}
\"\"\"

ABSOLUTE REQUIREMENTS:

• Draft a **DETAILED, FULL-LENGTH SOP**
• Language must be **formal, precise, and inspection-defensible**
• SOP must be suitable for direct implementation at a GMP site
• Avoid generic or high-level wording
• Do NOT ask questions
• Do NOT summarize briefly
• Do NOT mention AI or assumptions

MANDATORY SOP STRUCTURE  
(each section must be fully elaborated with clear intent and rationale):

1. Purpose  
   – Clearly define why this SOP exists and what GMP risk it controls

2. Scope  
   – Define applicability across sites, departments, products, and systems

3. Responsibility  
   – Explicit accountability for QA, Production, Engineering, and others

4. Definitions and Abbreviations  
   – Include GMP-relevant terminology

5. Materials, Equipment, and Systems  
   – Identify critical tools, equipment, and computerized systems

6. Procedure  
   – Step-by-step instructions
   – Clear sequencing
   – Control points and decision logic
   – Documentation requirements at each step

7. Documentation and Records  
   – What records are generated
   – Retention and review expectations

8. Deviations and Non-Conformance Handling  
   – How deviations from this SOP are identified and managed

9. Change Control  
   – How changes to this SOP or process are controlled

10. Training Requirements  
    – Initial and ongoing training expectations

11. Compliance and Regulatory References  
    – FDA 21 CFR, EU GMP, ICH, WHO, etc.

12. Revision History  
    – Provide a compliant revision history template

FORMAT RULES:

• Output must be **VALID HTML**
• Use headings (<h1>, <h2>) and paragraphs (<p>)
• No Markdown
• No bullet-only sections
• Professional GMP document tone

Return **ONLY HTML**.
    """.strip()

    html = answer_with_context(prompt)

    # Safety wrapper in case AI omits <html> tags
    if "<html" not in html.lower():
        html = f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>Standard Operating Procedure</title>
<style>
body {{
    font-family: Arial, sans-serif;
    font-size: 13px;
    line-height: 1.6;
}}
h1 {{
    font-size: 18px;
}}
h2 {{
    font-size: 15px;
    margin-top: 18px;
}}
p {{
    text-align: justify;
}}
</style>
</head>
<body>
{html}
</body>
</html>
"""

    return html
