"""Push "this case changed" to open screens through AppSync (D-72). Best effort: screens still poll as a fallback,
so a failed ping only means the change shows a few seconds later.

Pings carry no case data. Staff screens listen on topic "board"; a reporter's tracker listens on sha256(case id),
because the case id is the reporter's secret link (GET /track/{id}) and must not be broadcast."""
import hashlib
import json
import os
import urllib.request

MUTATION = "mutation($a:String!,$b:String!){a:publish(topic:$a){topic} b:publish(topic:$b){topic}}"


def topics(case_id):
    return ["board", hashlib.sha256(case_id.encode()).hexdigest()]


def ping(case_id):
    url = os.environ.get("APPSYNC_URL")
    if not url:
        return False
    try:
        import boto3
        from botocore.auth import SigV4Auth
        from botocore.awsrequest import AWSRequest

        a, b = topics(case_id)
        body = json.dumps({"query": MUTATION, "variables": {"a": a, "b": b}})
        req = AWSRequest("POST", url, data=body, headers={"content-type": "application/json"})
        SigV4Auth(boto3.Session().get_credentials(), "appsync", os.environ["AWS_REGION"]).add_auth(req)
        urllib.request.urlopen(urllib.request.Request(url, body.encode(), dict(req.headers), method="POST"), timeout=2)
        return True
    except Exception as e:  # never fail a case write because the push failed
        print(f"live ping failed: {e!r}")
        return False
