# template_engine.py
"""
Broader template engine: professional but adaptable templates for Finished Product,
API, Excipient, Primary/Secondary Packaging. Also contains the strict SYSTEM_PROMPT_MOA.

This version contains an ULTRA-STRICT API prompt that mandates full BP/EP-style test
battery: Identification, Related Substances (HPLC), TLC (if applicable), Assay (HPLC/titration),
Loss on Drying (LOD) and Karl Fischer, Residue on Ignition / Sulphated Ash, Chloride/Sulfate,
Heavy Metals / Elemental Impurities (ICP-MS/ICP-OES guidance), Melting point, Optical rotation,
pH, Microbial limits (if relevant), System suitability, calculations with examples, and
a final Prepared/Checked/Approved block.

The prompt instructs the LLM to:
 - produce a single, valid, self-contained HTML document,
 - include every required section in the specified order,
 - if a numeric value is unavailable in the reference, use conservative BP/Ph. Eur. style defaults
   and clearly mark the origin (e.g., "Value used from BP practice / default"),
 - include reagent recipes, instrument settings, sample/standard prep, system suitability,
   and worked numeric examples for each calculation.
"""

import html

# Strict MOA system prompt used by handlers
SYSTEM_PROMPT_MOA = (
    "You are a senior Analytical R&D / QC Scientist and professional technical writer "
    "for regulated pharmaceutical laboratories. Produce a COMPLETE, DETAILED Method of Analysis"
    " / Product Specification in VALID HTML ONLY. The HTML must be self-contained and follow "
    "good document structure using headings, tables, ordered lists, and preformatted blocks for calculations. "
    "Be exhaustive and procedural so a junior QC analyst can perform the tests without additional guidance. "
    "Include reagents, instrument settings, sample & standard preparation, stepwise procedures, "
    "system suitability, calculations with examples, acceptance criteria and a Prepared/Checked/Approved block. "
    "Do not output markdown or explanatory text outside the HTML document."
)

def _html_escape(s: str):
    return html.escape(s or "")

def _shorten(s: str, limit=12000):
    if not s:
        return ""
    return s if len(s) <= limit else s[:limit] + "\n\n...[truncated]..."

def _detect_basic_dosage(name: str, context: str):
    s = (name + " " + (context or "")[:1500]).lower()
    if any(x in s for x in ["tablet", "tab", "film coated", "chewable"]):
        return "tablet"
    if any(x in s for x in ["capsule", "cap"]):
        return "capsule"
    if "syrup" in s or "oral solution" in s:
        return "syrup"
    if "suspension" in s or "dry syrup" in s or "reconstitute" in s:
        return "suspension"
    if any(x in s for x in ["injection", "vial", "ampoule"]):
        return "injection"
    if any(x in s for x in ["ointment", "cream", "gel"]):
        return "ointment"
    if any(x in s for x in ["ophthalmic", "eye drop", "eye drops"]):
        return "ophthalmic"
    return "unspecified"

def get_prompt_for(name: str, pharm: str, monograph_text: str, detected_type: str, item_type: str = None):
    """
    Return a prompt string (user message) tailored broadly to type/dosage form.
    The prompt asks the LLM to produce full HTML.

    item_type: explicit user selection (e.g., 'api', 'excipient', 'finished product', 'packing', None)
               When present, item_type takes precedence over detected_type.
    """
    dt = (detected_type or "unknown").strip().lower()
    context = _shorten(monograph_text or "", limit=11000)
    dosage = _detect_basic_dosage(name, monograph_text)

    # Decide preferred branch: explicit user selection takes precedence
    it = (item_type or "").strip().lower()
    branch = it or dt or "unknown"

    # Provide high-level guidance and then pick a template branch
    header = []
    header.append("You are a senior QC/Analytical scientist and technical writer.")
    header.append(f"Product: {name}")
    header.append(f"Pharmacopeia: {pharm}")
    if it:
        header.append(f"Explicit item_type: {it}")
        # Strong guard for API: force heading & API-focused sections
        if it == "api":
            header.append(
                '***IMPORTANT: This is an API (active pharmaceutical ingredient) MOA. '
                'Force the top-level heading to "API — METHOD OF ANALYSIS" and ensure the document is API-focused: '
                'Include Description, Identification, Impurity profile, Loss on drying/Residue, Assay (HPLC/titration), '
                'Reagents & Standards, Storage & Stability, and Sign-off. Do NOT include finished-product tests like '
                'dissolution, weight variation, friability, hardness or disintegration.***'
            )
    if context:
        header.append("Reference monograph content (BEGIN):")
        header.append(context)
        header.append("Reference monograph content (END). Prefer these values when available.")
    header.append("")
    header.append("Output requirements (MUST):")
    header.append("- Return a single, complete VALID HTML document only.")
    header.append("- Use <h1>/<h2>/<h3> for section titles, <table> for spec tables, <ol>/<ul> for procedures and <pre> for calculations.")
    header.append("- Be exhaustive and procedural. Include reagent recipes, instrument models (examples), sample and standard prep, calculations with numeric examples, and system suitability for chromatographic methods.")
    header.append("- Include a final Prepared By / Checked By / Approved By table.")
    header.append("- Adapt sections based on product category and dosage form.")
    header.append("")

    # Branch selection based on branch variable (item_type > detected_type > unknown)
    if branch in ("api", "active pharmaceutical ingredient"):
        header.append(_prompt_api_brief(name))
    elif branch == "excipient":
        header.append(_prompt_excipient_brief(name))
    elif branch in ("primarypacking", "primary_packing", "primarypack"):
        header.append(_prompt_primary_pack_brief(name))
    elif branch in ("secondarypacking", "secondary_packing", "secondarypack"):
        header.append(_prompt_secondary_pack_brief(name))
    else:
        # finished product branch — choose by dosage
        if dosage in ("tablet", "capsule"):
            header.append(_prompt_finished_broad(name, dosage))
        elif dosage == "syrup":
            header.append(_prompt_syrup_brief(name))
        elif dosage == "suspension":
            header.append(_prompt_suspension_brief(name))
        elif dosage == "injection":
            header.append(_prompt_injection_brief(name))
        elif dosage in ("ointment", "gel"):
            header.append(_prompt_ointment_brief(name))
        elif dosage == "ophthalmic":
            header.append(_prompt_ophthalmic_brief(name))
        else:
            header.append(_prompt_finished_broad(name, dosage="unspecified"))

    return "\n".join(header)


# ---- Template fragments (concise but complete guidance) ----

def _prompt_finished_broad(name, dosage):
    return f"""
Draft a FINISHED PRODUCT SPECIFICATION / METHOD OF ANALYSIS in valid HTML for a {dosage or 'finished product'}.
Include:
01. DESCRIPTION - physical form, colour, packaging
02. IDENTIFICATION - 2 complementary tests (IR/UV/HPLC)
03. PHYSICAL PARAMETERS (adapted to dosage) - e.g., weight variation, hardness, friability, disintegration for solids; pH, viscosity for liquids.
04. ASSAY(S) - for each API present (create separate 04.x sub-sections): Principle, apparatus, column/mobile phase/wavelength, standard & sample preparation, exact stepwise procedure, system suitability, calculation & example, acceptance criteria.
05. RELATED SUBSTANCES / IMPURITIES - HPLC method, limits, reporting
06. MICROBIOLOGY (if applicable) - TAMC/TYMC/Specified organisms
07. PACKAGING & STORAGE - primary/secondary acceptance, conditions
08. RECORDS & SIGN-OFF - prepared/checked/approved table
Be procedural. Use tables for acceptance criteria and <pre> blocks for formula examples.
"""

def _prompt_api_brief(name):
    # ULTRA-STRICT API prompt — mandatory full BP/EP style MOA
    return f"""
Draft a FULL, PHARMACOPOEIAL-GRADE API METHOD OF ANALYSIS for <strong>{_html_escape(name)}</strong> in STRICT VALID HTML.

***YOU MUST INCLUDE ALL SECTIONS BELOW, IN THE ORDER SHOWN. DO NOT OMIT OR SUMMARIZE.***
If a numeric value is not present in the reference, choose a conservative BP/Ph.Eur style default and clearly annotate it as "Default / BP practice used" or "No reference — value chosen per BP practice".

1) TITLE & DOCUMENT CONTROL
- H1: "API — METHOD OF ANALYSIS: {name}"
- Metadata (Author, Version, Effective Date, Page x of y)

2) DESCRIPTION & CHEMICAL DATA
- Chemical name(s) / Synonyms / Empirical formula / Molecular weight / CAS (if known)
- Appearance, solubility profile (solvents), polymorphism notes, hygroscopicity
- Recommended storage conditions & container

3) REAGENTS, STANDARDS & INSTRUMENTATION
- Full reagent recipes (concentration, preparation steps, storage)
- Reference standard details (CRS name, potency, expiry, storage)
- Instrument examples & typical settings (HPLC model, column dimensions, detector)

4) SAMPLE & STANDARD PREPARATION
- Exact weighing, sample size, diluent composition, sonication, filtration, stability
- Standard stock and working solutions with example calculations (show math)

5) IDENTIFICATION (AT LEAST TWO COMPLEMENTARY TESTS)
- IR (KBr/ATR): method steps, acceptance criteria (peaks)
- UV: wavelength, solvent, acceptance
- HPLC retention time confirmation against CRS (if applicable)
- Provide stepwise procedures and acceptance rules

6) TESTS (MAIN SECTION) — For each test include: principle, apparatus/column, mobile phase, preparation, stepwise procedure, system suitability, example calculation, acceptance criteria.
- 6.1 Appearance / Clarity
- 6.2 pH of solution (method & acceptance)
- 6.3 Melting point / DSC (if applicable)
- 6.4 Optical rotation (if chiral)
- 6.5 Related Substances / Impurities (HPLC)
    - Complete chromatographic method: column, mobile phase (composition & pH), gradient/time profile, flow, temp, detector wavelength, injection volume, run time
    - System suitability: resolution, tailing, theoretical plates, %RSD
    - Prepare known impurity standards and define limits (A, B, C...); show calculation with correction factors
- 6.6 Thin Layer Chromatography (TLC) for specific impurities (if applicable)
    - Plate type, mobile phase composition, development, visualization, acceptance
- 6.7 Assay (PREFERRED: HPLC; ALTERNATIVE: titration where applicable)
    - Complete assay method, sample & standard prep, chromatographic conditions or titration endpoints, system suitability for assay, worked numerical example leading to % w/w
- 6.8 Loss on Drying (LOD) AND Karl Fischer (KF)
    - Provide BOTH methods with full procedure, sample size, apparatus, calculation formula, and recommended primary method (state preference)
- 6.9 Residue on Ignition / Sulphated Ash
    - Procedure (as per BP), furnace temp/time, calculation and acceptance
- 6.10 Chloride & Sulfate (if relevant)
    - Precipitation/titration or IC method, calculations and acceptance
- 6.11 Heavy Metals / Elemental Impurities
    - Include a BP/ICH Q3D-aware approach: limit test (colorimetric) AND ICP-MS/ICP-OES guidance for elemental impurities; sample prep, calibration, reporting (ppm)
- 6.12 Sulfated Ash / Inorganic Residue (if applicable)
- 6.13 Microbial Limits / Sterility / Endotoxin (if applicable)
    - TAMC/TYMC methods, specified organism tests, sterility/LAL where relevant
- 6.14 Other tests (particle size, polymorph assay) — include if relevant

7) SPECIFICATION TABLE
- Provide a clear <table> with Parameter | Method ref | Acceptance criteria | Test frequency | Remarks

8) CALCULATIONS & WORKED EXAMPLES
- For each numeric test include a worked example with numbers and show all steps (e.g., assay %, impurity % w/w, KF mg water/g).

9) SYSTEM SUITABILITY & VALIDATION NOTES
- Minimum system suitability criteria (plates, resolution, tailing), brief note on validation parameters (linearity range, accuracy, precision) and typical acceptance ranges.

10) PACKAGING, STORAGE & RETEST STATEMENT
- Recommended primary/secondary packaging, storage conditions, retest/shelf-life guidance.

11) DOCUMENT CONTROL & SIGN-OFF
- Prepared by / Checked by / Approved by table with roles and date fields.

ADDITIONAL REQUIREMENTS:
- Use <h1>/<h2>/<h3> appropriately. Use <table> for specifications. Use <ol>/<ul> for stepwise procedures and <pre> for calculation blocks.
- Keep the exact section order above. Insert section anchors (e.g., id attributes) where helpful.
- If the reference monograph provides numeric values, prefer those and cite "Source: reference monograph" inline near the table.
- If the monograph lacks a value, choose a conservative BP/Ph.Eur default, annotate the table with "Default used — follow CRS if available".
- Preserve TLC as allowed impurity method; include TLC method as supplementary to HPLC where relevant.
- Do not output any non-HTML text outside the HTML document.
"""

def _prompt_excipient_brief(name):
    return f"""
Draft an Excipient Specification/MOA in valid HTML.
Include: Description, Identification (IR/TLC), Physical tests (bulk/tapped density, PSD, LOD), Chemical tests, Microbiology (if relevant), Packaging, Sign-off. Provide stepwise methods.
"""

def _prompt_primary_pack_brief(name):
    return f"""
Draft a Primary Packaging Material Specification in valid HTML.
Include: Material description, Dimensional & physical tests (thickness, tensile, seal strength), Compatibility, WVTR/OTR if applicable, Sign-off.
"""

def _prompt_secondary_pack_brief(name):
    return f"""
Draft a Secondary Packaging Specification in valid HTML.
Include: Description, Dimensional tolerances, Print/graphics quality, Storage, Sign-off.
"""

def _prompt_syrup_brief(name):
    return """
Draft a syrup MOA in valid HTML.
Include: Description, Identification, pH, density, viscosity, assay (HPLC/UV), related substances, microbiology (preservative efficacy), packaging, sign-off.
"""

def _prompt_suspension_brief(name):
    return """
Draft an oral suspension MOA in valid HTML.
Include: Description, redispersibility, sedimentation, viscosity, particle size (if available), assay, microbiology, packaging, sign-off.
"""

def _prompt_injection_brief(name):
    return """
Draft a sterile injection MOA in valid HTML.
Include: Description, Identification, pH/osmolality, particulate matter (light obscuration), assay, sterility, endotoxin (LAL), packaging, sign-off.
"""

def _prompt_ointment_brief(name):
    return """
Draft a semisolid (ointment/gel) MOA in valid HTML.
Include: Description, Identification, viscosity/spreadability, assay, microbiology, packaging, sign-off.
"""

def _prompt_ophthalmic_brief(name):
    return """
Draft an ophthalmic MOA in valid HTML.
Include: Description, Identification, pH/osmolality, particulate matter, sterility, assay, packaging, sign-off.
"""
