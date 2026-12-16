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
for i in $(seq 12); do
  printf '%s\n' "                                          3 variables" \
    "  $(echo "1.5 + 0.25*$i" | bc) a_k" "  3.3 b" "  2.2 c" \
    "                                          2 functions" \
    "  1 ASV_1:y_max" "  1 ASV_2:z_min" \
    "  0 derivative_variables" "  0 analysis_components" "  1:$i eval_id" > p$i.in
  PZ_DISPATCH=sqs "$PY" "$ROOT/dakota/driver.py" --corners corners.json p$i.in r$i.out &
done
sleep 1.5; kill -9 ${pids[0]}; echo "killed worker 1 without warning"
touch NOTICE2; echo "sent an interruption notice to worker 2"
PZ_NOTICE_FILE=$T/NOTICE4 "$PY" "$ROOT/spot/aws/worker_sqs.py" > w4.log 2>&1 & pids+=($!)
echo "started a replacement worker"
for i in $(seq 12); do while [ ! -s r$i.out ]; do sleep 0.5; done; done
echo "SQS runs by number of earlier attempts:"
"$PY" -c "
import json,collections
rs=[json.loads(l) for l in open('evals.jsonl')]
print(dict(collections.Counter(r['result']['attempts'] for r in rs)))"
mv evals.jsonl evals_sqs.jsonl
fail=0
for i in $(seq 12); do
  PZ_DISPATCH=local "$PY" "$ROOT/dakota/driver.py" --corners corners.json p$i.in l$i.out
  cmp -s r$i.out l$i.out || { echo "MISMATCH eval $i"; fail=1; }
done
[ $fail = 0 ] && echo "PASS: all 12 SQS evaluations match a direct local run" || exit 1
