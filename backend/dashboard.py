"""Install the demo CloudWatch dashboard with the operator's AWS CLI profile."""
import json
import subprocess

REGION = "ap-southeast-2"
NAME = "RaatRescueOps"


def dashboard(functions):
    sources = " | ".join(f"SOURCE '/aws/lambda/{functions[name]}'" for name in ("ApiFunction", "EnrichFunction"))
    queries = [
        ("Reports accepted by source", 'filter operation = "report" | stats count(*) by bin(5m), seed'),
        ("Report to claim · seconds", 'filter operation = "dispatch" | stats avg(seconds), max(seconds) by bin(5m)'),
        ("Shelter outcomes", 'filter operation in ["denial","reroute","arrival"] | stats count(*) by bin(5m), operation'),
        ("Intake and recovery", 'filter operation in ["intake_complete","invoke_failed","intake_failed","intake_retry","schedule_failed","recheck_recovered"] | stats count(*) by bin(5m), operation'),
    ]
    return {"start": "-PT6H", "widgets": [
        {"type": "log", "x": 12 * (i % 2), "y": 7 * (i // 2), "width": 12, "height": 7,
         "properties": {"region": REGION, "title": title, "view": "bar", "query": f"{sources} | {query}"}}
        for i, (title, query) in enumerate(queries)]}


if __name__ == "__main__":
    resources = json.loads(subprocess.check_output([
        "aws", "cloudformation", "list-stack-resources", "--region", REGION,
        "--stack-name", "raat-rescue-ops", "--output", "json"]))["StackResourceSummaries"]
    body = dashboard({r["LogicalResourceId"]: r["PhysicalResourceId"] for r in resources})
    assert len(body["widgets"]) == 4
    subprocess.run(["aws", "cloudwatch", "put-dashboard", "--region", REGION, "--dashboard-name", NAME,
                    "--dashboard-body", json.dumps(body)], check=True)
