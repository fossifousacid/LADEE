# Running the Dakota studies on EC2 Spot

**Status:** this template has not been deployed. Nothing here has been run
against a real AWS account. The SQS + S3 code path *has* been run end to end
against moto, a local fake of AWS (`test_with_moto.sh`), including a worker
killed mid-job and a worker that got an interruption notice. `cfn-lint`
passes on `stack.yaml`.

## Shape of it

```
 head node (on-demand, or your laptop)          EC2 Spot Auto Scaling group
 ┌────────────────────────────────┐            ┌──────────────────────────┐
 │ dakota ─batch─▶ study.py       │──send────▶ │ SQS job queue            │
 │   (Dakota's Python API,        │            │   visibility 30 s        │
 │    one batch of N evaluations) │            │   ↳ dead-letter queue    │
 │                                │            │     after 5 receives     │
 │ dispatch.py waits for          │◀──poll──── │ S3 pz/results/<id>.json  │
 │ s3://bucket/pz/results/<id>    │            │                          │
 └────────────────────────────────┘            │ instance: 1 worker/vCPU  │
                                               │  worker_sqs.py → ngspice │
                                               └──────────────────────────┘
```

Dakota doesn't know about spot. It runs inside `dakota/study.py` through its
Python API and hands over a batch of evaluations at a time; each becomes a
job, all of them go on SQS (`dakota/dispatch.py`), and the batch returns when
every result object has appeared in S3. Each instance runs one worker per vCPU, so one
ngspice process per core.

## What happens when spot takes an instance back

| Layer | What it does |
|---|---|
| Worker | Polls instance metadata (`spot/instance-action`) every 5 s. On the 2-minute notice it stops taking jobs and finishes the one in hand. |
| SQS | A worker holds a job by extending its visibility timeout every few seconds. If the instance dies without warning, the heartbeat stops, the job reappears after ≤30 s and another worker takes it. |
| Dead-letter queue | A job received 5 times (it keeps killing workers, or the model never converges) goes to the DLQ instead of looping forever. |
| dispatch.py | Gives up on a job after `PZ_JOB_TIMEOUT_S` (default 600 s) with no result, and marks it failed. |
| study.py | Gives Dakota the study's penalty values for a failed evaluation, so one bad point doesn't stop the study. |
| Study store | If the head node itself dies, run the study again: every evaluation already in `results/studies.sqlite` is taken from there, not simulated again. |
| ASG | `CapacityRebalance` and the `price-capacity-optimized` strategy over 8 instance types replace lost capacity from the pools least likely to be reclaimed. |

Results are written to S3 before the message is deleted, so a job that runs
twice (possible with any at-least-once queue) just writes the same answer
twice.

## Steps

You need the AWS CLI v2, credentials allowed to create the stack's
resources (CloudFormation, IAM role and instance profile, SQS, S3, EC2
launch template, Auto Scaling), and two or more subnets with outbound
internet access (workers install ngspice from Ubuntu's archive at boot).

```bash
spot/aws/fleet.sh deploy subnet-aaa,subnet-bbb   # stack with 0 instances, costs ~nothing
spot/aws/fleet.sh push                           # upload circuit/models/sim/spot code
eval "$(spot/aws/fleet.sh env)"                  # PZ_DISPATCH, PZ_SQS_URL, PZ_S3_BUCKET
spot/aws/fleet.sh up 10                          # 10 spot instances start paying now
pz-dakota-python dakota/moga.py topo=7 mode=aws  # Dakota on this machine, sims on spot
spot/aws/fleet.sh status                         # queue depth, dead letters, instances
spot/aws/fleet.sh down                           # back to 0 instances
spot/aws/fleet.sh delete                         # remove everything
```

The head node needs `python3` with `boto3`, and permission to send to the
job queue and read `pz/results/*` from the bucket.

For `mc_process` set `evaluation_concurrency` to the number of vCPUs in the
fleet (for example 10 × c7a.2xlarge = 80). For the pattern search the useful
concurrency is about 2 × the number of design variables; extra workers sit
idle, so keep that fleet small.

Look at dead letters with:

```bash
aws sqs receive-message --queue-url "$(aws cloudformation describe-stacks \
  --stack-name pz-spot --query "Stacks[0].Outputs[?OutputKey=='DeadLetterQueueUrl'].OutputValue" \
  --output text)" --max-number-of-messages 10
```

## Cost

`spot/cost_estimate.py` turns run count and seconds per run into
instance-hours and dollars. See the top-level README for the numbers and
their sources. This circuit takes about 0.08 s per ngspice run, so request
charges can be a bigger share than compute unless you put many runs in
each job.
