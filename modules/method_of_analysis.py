# method_of_analysis.py

# Define the MethodOfAnalysisInput class
class MethodOfAnalysisInput:
    def __init__(self, method_id, method_title, product_or_material_name, sample_type, purpose, scope, principle, references, reagents, standards, equipment, chromatographic_conditions, standard_preparation, sample_preparation, procedure, system_suitability, calculation, acceptance_criteria, validation_status, safety_precautions):
        self.method_id = method_id
        self.method_title = method_title
        self.product_or_material_name = product_or_material_name
        self.sample_type = sample_type
        self.purpose = purpose
        self.scope = scope
        self.principle = principle
        self.references = references
        self.reagents = reagents
        self.standards = standards
        self.equipment = equipment
        self.chromatographic_conditions = chromatographic_conditions
        self.standard_preparation = standard_preparation
        self.sample_preparation = sample_preparation
        self.procedure = procedure
        self.system_suitability = system_suitability
        self.calculation = calculation
        self.acceptance_criteria = acceptance_criteria
        self.validation_status = validation_status
        self.safety_precautions = safety_precautions


# Generate HTML from the MethodOfAnalysisInput
def generate_moa_html(data):
    html_content = f"""
    <html>
        <head><title>Method of Analysis - {data.method_id}</title></head>
        <body>
            <h1>Method of Analysis: {data.method_title}</h1>
            <p><strong>Method ID:</strong> {data.method_id}</p>
            <p><strong>Product/Material Name:</strong> {data.product_or_material_name}</p>
            <p><strong>Sample Type:</strong> {data.sample_type}</p>
            <p><strong>Purpose:</strong> {data.purpose}</p>
            <p><strong>Scope:</strong> {data.scope}</p>
            <p><strong>Principle:</strong> {data.principle}</p>
            <p><strong>References:</strong> {", ".join(data.references)}</p>
            <p><strong>Reagents:</strong> {", ".join(data.reagents)}</p>
            <p><strong>Standards:</strong> {", ".join(data.standards)}</p>
            <p><strong>Equipment:</strong> {", ".join(data.equipment)}</p>
            <p><strong>Chromatographic Conditions:</strong> {data.chromatographic_conditions}</p>
            <p><strong>Standard Preparation:</strong> {data.standard_preparation}</p>
            <p><strong>Sample Preparation:</strong> {data.sample_preparation}</p>
            <p><strong>Procedure:</strong> {data.procedure}</p>
            <p><strong>System Suitability:</strong> {data.system_suitability}</p>
            <p><strong>Calculation:</strong> {data.calculation}</p>
            <p><strong>Acceptance Criteria:</strong> {data.acceptance_criteria}</p>
            <p><strong>Validation Status:</strong> {data.validation_status}</p>
            <p><strong>Safety Precautions:</strong> {data.safety_precautions}</p>
        </body>
    </html>
    """
    return html_content
