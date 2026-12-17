"""Expand the SAM transform locally into plain CloudFormation.

Our account rejects the server-side AWS::Serverless transform ("security token
invalid", see decisions.md D-25), while plain CloudFormation works. So we run
SAM's own translator here and deploy the result.

Usage: python backend/translate.py <packaged.yaml> <out.json>
"""
import json
import sys

import boto3
from samtranslator.public.translator import ManagedPolicyLoader
from samtranslator.translator.transform import transform
from samtranslator.yaml_helper import yaml_parse


def main(src, dst):
    with open(src) as f:
        template = yaml_parse(f.read())
    loader = ManagedPolicyLoader(boto3.client("iam"))
    out = transform(template, {}, loader)
    with open(dst, "w") as f:
        json.dump(out, f)


if __name__ == "__main__":
    main(*sys.argv[1:3])
