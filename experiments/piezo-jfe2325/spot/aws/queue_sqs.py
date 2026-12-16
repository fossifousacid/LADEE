"""Amazon SQS + S3 backend for the Dakota driver (producer side).

Jobs go out as SQS messages; workers on spot instances write each
result to s3://$PZ_S3_BUCKET/$PZ_S3_PREFIX/results/<job id>.json and only
then delete the message. If a spot instance is reclaimed mid-job, the
message is not deleted, becomes visible again when its visibility
timeout runs out, and another worker runs it. After maxReceiveCount
deliveries SQS moves it to the dead-letter queue.

Environment:
  PZ_SQS_URL    job queue URL (stack output JobQueueUrl)
  PZ_S3_BUCKET  results bucket (stack output ResultsBucket)
  PZ_S3_PREFIX  optional key prefix, e.g. the study name
  AWS_ENDPOINT_URL  only for testing against a local mock (moto)
"""
import json, os, time
import boto3
from botocore.exceptions import ClientError


class SqsQueue:
    def __init__(self):
        self.url = os.environ['PZ_SQS_URL']
        self.bucket = os.environ['PZ_S3_BUCKET']
        self.prefix = os.environ.get('PZ_S3_PREFIX', 'pz').strip('/')
        self.sqs = boto3.client('sqs')
        self.s3 = boto3.client('s3')
        self._polls = 0

    def key(self, job_id):
        return f'{self.prefix}/results/{job_id}.json'

    def submit(self, job):
        self.sqs.send_message(QueueUrl=self.url, MessageBody=json.dumps(job))

    def result(self, job_id):
        # back off: 0.2 s, 0.4 s, ... up to 2 s between S3 GETs
        self._polls += 1
        time.sleep(min(2.0, 0.2 * self._polls) - 0.05)
        try:
            obj = self.s3.get_object(Bucket=self.bucket, Key=self.key(job_id))
        except ClientError as e:
            if e.response['Error']['Code'] in ('NoSuchKey', '404'):
                return None
            raise
        return json.loads(obj['Body'].read())

    def is_dead(self, job_id):
        return False        # dead letters are inspected after the run, see README
