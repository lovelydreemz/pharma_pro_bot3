# Inside modules/change_control.py

# Define the ChangeControlInput class
class ChangeControlInput:
    def __init__(self, cc_id, date_initiated, initiator, department, change_type, priority, proposed_change,
                 justification, products_impacted, batches_impacted, risk_assessment, impact_on_validation,
                 impact_on_qms, impact_on_regulatory, action_plan, responsible_person, target_date, approver):
        self.cc_id = cc_id
        self.date_initiated = date_initiated
        self.initiator = initiator
        self.department = department
        self.change_type = change_type
        self.priority = priority
        self.proposed_change = proposed_change
        self.justification = justification
        self.products_impacted = products_impacted
        self.batches_impacted = batches_impacted
        self.risk_assessment = risk_assessment
        self.impact_on_validation = impact_on_validation
        self.impact_on_qms = impact_on_qms
        self.impact_on_regulatory = impact_on_regulatory
        self.action_plan = action_plan
        self.responsible_person = responsible_person
        self.target_date = target_date
        self.approver = approver


# Generate HTML from the ChangeControlInput
def generate_cc_html(data):
    # HTML template for Change Control
    html_content = f"""
    <html>
        <head><title>Change Control - {data.cc_id}</title></head>
        <body>
            <h1>Change Control Request: {data.cc_id}</h1>
            <p><strong>CC ID:</strong> {data.cc_id}</p>
            <p><strong>Date Initiated:</strong> {data.date_initiated}</p>
            <p><strong>Initiator:</strong> {data.initiator}</p>
            <p><strong>Department:</strong> {data.department}</p>
            <p><strong>Change Type:</strong> {data.change_type}</p>
            <p><strong>Priority:</strong> {data.priority}</p>
            <p><strong>Proposed Change:</strong> {data.proposed_change}</p>
            <p><strong>Justification:</strong> {data.justification}</p>
            <p><strong>Products Impacted:</strong> {", ".join(data.products_impacted)}</p>
            <p><strong>Batches Impacted:</strong> {", ".join(data.batches_impacted)}</p>
            <p><strong>Risk Assessment:</strong> {data.risk_assessment}</p>
            <p><strong>Impact on Validation:</strong> {data.impact_on_validation}</p>
            <p><strong>Impact on QMS:</strong> {data.impact_on_qms}</p>
            <p><strong>Impact on Regulatory:</strong> {data.impact_on_regulatory}</p>
            <p><strong>Action Plan:</strong> {", ".join(data.action_plan)}</p>
            <p><strong>Responsible Person(s):</strong> {data.responsible_person}</p>
            <p><strong>Target Date:</strong> {data.target_date}</p>
            <p><strong>Approver:</strong> {data.approver}</p>
        </body>
    </html>
    """
    return html_content
