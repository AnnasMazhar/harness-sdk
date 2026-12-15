"""Unit tests for the shared S3 bucket provisioning helper used by the integ suites."""

from botocore.client import ClientError

from tests_integ._s3 import ensure_bucket


class FakeClient:
    """Minimal S3 client stand-in that fails the first ``failures`` create calls."""

    def __init__(self, failures):
        self.failures = list(failures)
        self.calls = []

    def create_bucket(self, **kwargs):
        self.calls.append(kwargs)
        if self.failures:
            raise self.failures.pop(0)
        return {"Bucket": kwargs["Bucket"]}


def client_error(code):
    """Build a ClientError carrying the given AWS error code."""
    return ClientError({"Error": {"Code": code, "Message": code}}, "CreateBucket")


def test_creates_bucket_when_absent():
    client = FakeClient([])

    ensure_bucket(client, "bucket")

    assert client.calls == [{"Bucket": "bucket", "CreateBucketConfiguration": {"LocationConstraint": "us-west-2"}}]


def test_bucket_already_owned_is_success():
    client = FakeClient([client_error("BucketAlreadyOwnedByYou")])

    ensure_bucket(client, "bucket")

    assert len(client.calls) == 1


def test_concurrent_create_conflict_is_retried():
    client = FakeClient([client_error("OperationAborted"), client_error("OperationAborted")])
    slept = []

    ensure_bucket(client, "bucket", delay_seconds=0.01, sleep=slept.append)

    assert len(client.calls) == 3
    assert slept == [0.01, 0.01]


def test_conflict_exhausted_attempts_raises():
    client = FakeClient([client_error("OperationAborted")] * 5)

    try:
        ensure_bucket(client, "bucket", attempts=3, delay_seconds=0.01, sleep=lambda _: None)
    except ClientError as error:
        assert error.response["Error"]["Code"] == "OperationAborted"
    else:
        raise AssertionError("expected ClientError")


def test_other_error_is_not_swallowed():
    client = FakeClient([client_error("AccessDenied")])

    try:
        ensure_bucket(client, "bucket")
    except ClientError as error:
        assert error.response["Error"]["Code"] == "AccessDenied"
    else:
        raise AssertionError("expected ClientError")
