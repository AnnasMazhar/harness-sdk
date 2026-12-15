"""Shared S3 bucket provisioning for integration tests.

Integration tests that store session state in S3 all target the same account-scoped
bucket, so two suites (or two CI runs) can call ``CreateBucket`` for the same name at
the same time. AWS resolves that race by letting one caller win and rejecting the other
with ``OperationAborted`` (HTTP 409), which is a transient conflict rather than a
misconfiguration. This module owns that handling so every integ suite treats it the
same way instead of re-deriving it.
"""

from __future__ import annotations

import time
from typing import Any

from botocore.client import ClientError

# Concurrent CreateBucket calls for one name: the loser gets a 409 and must retry.
_CONFLICT_CODE = "OperationAborted"

# The bucket already exists and is owned by the calling account.
_OWNED_CODE = "BucketAlreadyOwnedByYou"

_MAX_ATTEMPTS = 5
_RETRY_DELAY_SECONDS = 2.0


def ensure_bucket(
    client: Any,
    bucket_name: str,
    region_name: str = "us-west-2",
    attempts: int = _MAX_ATTEMPTS,
    delay_seconds: float = _RETRY_DELAY_SECONDS,
    sleep: Any = time.sleep,
) -> None:
    """Create ``bucket_name`` unless it already exists, tolerating concurrent creators.

    Args:
        client: A boto3 S3 client or resource able to call ``create_bucket``.
        bucket_name: The bucket to create.
        region_name: The region the bucket is created in.
        attempts: How many times to retry a conflicting create before giving up.
        delay_seconds: Seconds to wait between retries.
        sleep: Sleep function, injectable for tests.

    Raises:
        ClientError: If the create fails for a reason other than a retryable conflict.
    """
    for attempt in range(attempts):
        try:
            client.create_bucket(Bucket=bucket_name, CreateBucketConfiguration={"LocationConstraint": region_name})
            return
        except ClientError as error:
            code = error.response.get("Error", {}).get("Code", "")
            if code == _OWNED_CODE:
                return
            if code != _CONFLICT_CODE:
                raise
            if attempt == attempts - 1:
                raise
            sleep(delay_seconds)
