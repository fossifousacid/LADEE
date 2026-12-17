#!/usr/bin/env bash
# Exercise the real SQS + S3 code path against moto, a local fake of AWS.
# No AWS account is touched. Needs: pip install boto3 "moto[server]".
#
# What it checks: 12 Dakota-style evaluations go through SQS to 3 workers
# while one worker is killed mid-job (no warning) and another gets a spot
# interruption notice. Every evaluation must still come back with the same
# numbers as a direct local run.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
PY=${PY:-python3}
T=$(mktemp -d); cd "$T"; echo "work dir $T"
export AWS_ACCESS_KEY_ID=test AWS_SECRET_ACCESS_KEY=test AWS_DEFAULT_REGION=us-east-1
export AWS_ENDPOINT_URL=http://127.0.0.1:5055 PZ_VISIBILITY_S=3 PZ_IMDS=http://127.0.0.1:9
export PZ_SIM=selftest   # spot/jobs.py's stand-in simulator: no circuit needed
echo '{"corners": [{"name": "cold", "temp": -40}, {"name": "hot", "temp": 70}]}' > corners.json
"$PY" -m moto.server -p 5055 > moto.log 2>&1 & MOTO=$!
pids=()
trap 'kill $MOTO ${pids[@]:-} 2>/dev/null || true' EXIT
sleep 2
"$PY" - <<'PY' > env.sh
import boto3, json
sqs = boto3.client('sqs'); s3 = boto3.client('s3')
dlq = sqs.create_queue(QueueName='pz-dlq')['QueueUrl']
arn = sqs.get_queue_attributes(QueueUrl=dlq, AttributeNames=['QueueArn'])['Attributes']['QueueArn']
q = sqs.create_queue(QueueName='pz-jobs', Attributes={'VisibilityTimeout': '3',
      'RedrivePolicy': json.dumps({'deadLetterTargetArn': arn, 'maxReceiveCount': '5'})})['QueueUrl']
s3.create_bucket(Bucket='pz-results')
print(f'export PZ_SQS_URL={q}\nexport PZ_S3_BUCKET=pz-results')
PY
. ./env.sh
for w in 1 2 3; do
  PZ_NOTICE_FILE=$T/NOTICE$w "$PY" "$ROOT/spot/aws/worker_sqs.py" > w$w.log 2>&1 & pids+=($!)
done
# 12 jobs through dakota/dispatch.py's run_batch, the way dakota/study.py
# sends a batch of evaluations, in the background so workers can be killed
"$PY" - "$ROOT" > batch.log 2>&1 <<'PY' &
import json, sys
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + '/dakota')
import dispatch
from spot.aws.queue_sqs import SqsQueue
cs = json.load(open('corners.json'))['corners']
jobs = [{'id': f'ev{i}', 'sim': 'selftest', 'design': {'a': 1500 + 250 * i, 'b': 3.3, 'c': 2.2}, 'corners': cs}
        for i in range(1, 13)]
json.dump(jobs, open('jobs.json', 'w'))
json.dump(dispatch.run_batch(SqsQueue(), jobs), open('sqs.json', 'w'))
PY
BATCH=$!
sleep 1.5; kill -9 ${pids[0]}; echo "killed worker 1 without warning"
touch NOTICE2; echo "sent an interruption notice to worker 2"
PZ_NOTICE_FILE=$T/NOTICE4 "$PY" "$ROOT/spot/aws/worker_sqs.py" > w4.log 2>&1 & pids+=($!)
echo "started a replacement worker"
wait $BATCH
echo "SQS runs by number of earlier attempts:"
"$PY" - "$ROOT" <<'PY'
import collections, json, sys
sys.path.insert(0, sys.argv[1])
from spot import jobs as J
sqs = json.load(open('sqs.json'))
print(dict(collections.Counter(r['attempts'] for r in sqs.values() if r)))
fail = 0
for job in json.load(open('jobs.json')):
    r = sqs.get(job['id'])
    local = J.execute(dict(job))
    if not r or [c['metrics'] for c in r['corners']] != [c['metrics'] for c in local['corners']]:
        print('MISMATCH', job['id']); fail = 1
print('PASS: all 12 SQS evaluations match a direct local run' if not fail else 'FAIL')
sys.exit(fail)
PY
