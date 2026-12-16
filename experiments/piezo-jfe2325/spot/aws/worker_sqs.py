"""Spot-instance worker for the SQS backend (consumer side).

Run one per vCPU (the user-data starts them as systemd units).
Loop: long-poll SQS for one job, run it, put the result in S3, delete
the message. A watcher thread polls the instance metadata service for
the spot interruption notice; once it appears, the worker takes no new
job, finishes the one in hand (a few seconds at most here, well inside
the 2-minute warning) and exits. A job lost to a hard reclaim comes back
on the queue VISIBILITY_S seconds later; while a job runs, a heartbeat
keeps extending its visibility so long simulations are not run twice.
"""
import json, os, sys, threading, time, urllib.request

import boto3

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from spot import jobs  # noqa: E402

IMDS = os.environ.get('PZ_IMDS', 'http://169.254.169.254')
VISIBILITY_S = int(os.environ.get('PZ_VISIBILITY_S', '30'))
stop = threading.Event()


def imds_token():
    req = urllib.request.Request(f'{IMDS}/latest/api/token', method='PUT',
                                 headers={'X-aws-ec2-metadata-token-ttl-seconds': '300'})
    return urllib.request.urlopen(req, timeout=2).read().decode()


def watch_for_interruption():
    """Set `stop` when EC2 schedules this spot instance for reclaim."""
    notice_file = os.environ.get('PZ_NOTICE_FILE')         # tests only
    while not stop.is_set():
        try:
            if notice_file:
                if os.path.exists(notice_file):
                    stop.set()
            else:
                tok = imds_token()
                req = urllib.request.Request(f'{IMDS}/latest/meta-data/spot/instance-action',
                                             headers={'X-aws-ec2-metadata-token': tok})
                urllib.request.urlopen(req, timeout=2)   # 404 until a notice exists
                stop.set()
        except Exception:
            pass
        stop.wait(5)


def main():
    url = os.environ['PZ_SQS_URL']
    bucket = os.environ['PZ_S3_BUCKET']
    prefix = os.environ.get('PZ_S3_PREFIX', 'pz').strip('/')
    sqs, s3 = boto3.client('sqs'), boto3.client('s3')
    threading.Thread(target=watch_for_interruption, daemon=True).start()
    while not stop.is_set():
        r = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=1, WaitTimeSeconds=5,
                                VisibilityTimeout=VISIBILITY_S,
                                AttributeNames=['ApproximateReceiveCount'])
        for msg in r.get('Messages', []):
            job = json.loads(msg['Body'])
            job['attempts'] = int(msg['Attributes']['ApproximateReceiveCount']) - 1
            done = threading.Event()

            def keep_leased():          # long jobs: keep pushing the timeout out
                while not done.wait(VISIBILITY_S / 3):
                    sqs.change_message_visibility(QueueUrl=url, ReceiptHandle=msg['ReceiptHandle'],
                                                  VisibilityTimeout=VISIBILITY_S)
            threading.Thread(target=keep_leased, daemon=True).start()
            result = jobs.execute(job)
            done.set()
            s3.put_object(Bucket=bucket, Key=f"{prefix}/results/{job['id']}.json",
                          Body=json.dumps(result).encode(), ContentType='application/json')
            sqs.delete_message(QueueUrl=url, ReceiptHandle=msg['ReceiptHandle'])


if __name__ == '__main__':
    main()
