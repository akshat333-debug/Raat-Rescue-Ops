#!/usr/bin/env bash
# Give judges shared logins: sets one password on the test users (4 vans, a caretaker, the control room) and writes it into README.md.
# The password is typed here (hidden) and never passed on the command line.
# Usage (from repo root): backend/demo-logins.sh
# After judging, run it again with a new password and answer n to lock judges out.
set -euo pipefail
REGION=ap-southeast-2
POOL=$(aws cloudformation describe-stacks --region $REGION --stack-name raat-rescue-ops \
  --query "Stacks[0].Outputs[?OutputKey=='UserPoolId'].OutputValue" --output text)
read -rsp "Demo password (10+ chars, a number and a lowercase letter): " PW; echo
read -rsp "Again: " PW2; echo
[ "$PW" = "$PW2" ] || { echo "Passwords differ"; exit 1; }
# The CLI cannot read --cli-input-json from a pipe on macOS, so use a private temp file, deleted on exit.
J=$(mktemp); chmod 600 "$J"; trap 'rm -f "$J"' EXIT
for U in van-7 van-8 van-9 van-10 caretaker-1 coordinator-1; do
  PW="$PW" U="$U" POOL="$POOL" python3 -c 'import json,os;print(json.dumps({"UserPoolId":os.environ["POOL"],"Username":os.environ["U"],"Password":os.environ["PW"],"Permanent":True}))' > "$J"
  aws cognito-idp admin-set-user-password --region $REGION --cli-input-json "file://$J"
  echo "set $U"
done
read -rp "Publish this password in README.md and push? [y/N] " OK
[ "$OK" = y ] || { echo "Passwords set, README unchanged"; exit 0; }
PW="$PW" python3 - <<'PY'
import os, re
p = "README.md"
s = open(p).read()
s2 = re.sub(r"(<!-- demo-password -->)`[^`]*`", lambda m: m.group(1) + "`" + os.environ["PW"] + "`", s)
assert s2 != s or "`" + os.environ["PW"] + "`" in s, "demo-password marker not found in README.md"
open(p, "w").write(s2)
PY
git add README.md && git commit -qm "Judge demo logins" && git push -q && echo "README updated and pushed"
