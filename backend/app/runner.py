"""One invocation drains the current intent. No event supplies content or URLs."""

import argparse
import json
import os
import re
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from urllib.parse import urlsplit

import boto3
import urllib3
from boto3.dynamodb.conditions import Key
from botocore.config import Config

from app import static_site as site
from app.amplify_reader import Building, Reader, TransientRead, observe, require
from app.reader_edges import EdgeChecks
from app.resume import read_version


class JournalFailure(RuntimeError):
    """Stop this attempt before any dependent side effect."""


def run(table, reader, expected=None, *, renew_upload=False, retry_failed=False):
    def head():
        return table.get_item(Key=site.HEAD, ConsistentRead=True).get("Item", {})

    job = head()
    release = job.get("release_id")
    require(not expected or release == expected, "Superseded release")
    if not release or job["state"] == "confirmed":
        return job.get("state", "idle")
    revision = job["revision"]
    state = job.get("journal", {})

    def eligible():
        current = observe(head)
        require(
            current.get("release_id") == release and current["revision"] == revision,
            "Superseded attempt",
        )

    def save_status(status, **changes):
        nonlocal revision
        candidate = {**state, **changes}
        # Only one worker can win the transition to promoting. No lease
        # expiry can authorize a second request while the first is in flight.
        barrier = "SET promoting = :yes," if candidate.get("promoting") else "SET"
        remove = "" if candidate.get("promoting") else " REMOVE promoting"
        values = {
            ":id": release,
            ":old": revision,
            ":new": revision + 1,
            ":journal": candidate,
            ":status": status,
        }
        if candidate.get("promoting"):
            values[":yes"] = True
        try:
            table.update_item(
                Key=site.HEAD,
                ConditionExpression="release_id = :id AND #r = :old",
                UpdateExpression=barrier
                + " #r = :new, #j = :journal, #s = :status"
                + remove,
                ExpressionAttributeNames={"#s": "state", "#r": "revision", "#j": "journal"},
                ExpressionAttributeValues=values,
            )
        except Exception as exc:
            raise JournalFailure from exc
        state.update(changes)
        revision += 1

    def save(**changes):
        save_status("confirmed" if changes.get("confirmed") else "pending", **changes)

    if retry_failed:
        require(
            expected == release
            and state.get("deployment")
            and not state.get("promoting")
            and not state.get("routed")
            and state.get("target") == reader.production_arn,
            "Expected a named release before promotion",
        )
        reader.preflight()
        failed = reader.client.get_deployment(
            **reader.target, DeploymentId=state["deployment"]
        )
        require(
            failed["DeploymentId"] == state["deployment"]
            and failed["Status"] in ("FAILED", "CANCELLED", "EXPIRED"),
            "Deployment failure not established",
        )
        save(deployment=None, creating=False, requesting=False, source=None)

    if renew_upload:
        require(
            expected == release
            and not state.get("creating")
            and not state.get("deployment"),
            "Renew only an identified pre-deployment upload",
        )
        save(requesting=False, source=None)

    try:
        with TemporaryDirectory() as tmp:
            directory = Path(tmp) / "release-current"
            directory.mkdir()
            version = os.environ["RESUME_VERSION"]
            if version:
                s3 = boto3.client("s3", config=Config(ignore_configured_endpoint_urls=True))
                pdf = read_version(s3, os.environ["RESUME_BUCKET"], version)
                (directory / "resume.pdf").write_bytes(pdf)
            site._render(observe(site._snapshot, table, "", None), directory)

            def rows(pk):
                options = {}
                while True:
                    page = observe(
                        table.query,
                        KeyConditionExpression=Key("PK").eq(pk),
                        ConsistentRead=True,
                        **options,
                    )
                    yield from page["Items"]
                    if not page.get("LastEvaluatedKey"):
                        return
                    options["ExclusiveStartKey"] = page["LastEvaluatedKey"]

            slugs = tuple(item["SK"] for item in rows("PATH"))
            require(
                all(re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", s) for s in slugs),
                "Invalid path",
            )
            domains = tuple(
                item["domain"] for item in rows("SITE") if item["SK"] != "PUBLICATION"
            )
            checks = replace(
                reader.observer, historical_slugs=slugs, known_domains=domains
            )

            def remember(deployment):
                # Retain probe targets even if Amplify later prunes its history.
                table.update_item(
                    Key={"PK": "SITE", "SK": "DEPLOY#" + deployment["DeploymentId"]},
                    UpdateExpression="SET #d = :domain",
                    ConditionExpression="attribute_not_exists(#d) OR #d = :domain",
                    ExpressionAttributeNames={"#d": "domain"},
                    ExpressionAttributeValues={":domain": deployment["DomainName"]},
                )

            reader = replace(reader, observer=checks, remember=remember)
            eligible()
            reader.deliver(directory, release, state, save, eligible)
            return "confirmed"
    except JournalFailure:
        # A matching revision could also belong to a competing worker.
        # Never infer ownership or send a switch from a read-back.
        current = head()
        require(current.get("release_id") == release, "Superseded release")
        if current["state"] == "confirmed":
            return "confirmed"
        if current["state"] != "pending":
            raise
        return "pending"
    except (Building, TransientRead):
        if job["state"] != "pending":
            save_status("pending")
        return "pending"
    except Exception:
        # A stale worker cannot overwrite a newer journal or its status.
        save_status("error")
        raise


def observer(arn, request):
    login = os.environ["LOGIN_ORIGIN"]
    require(re.fullmatch(r"https://[a-z0-9.-]+", login), "Invalid login origin")

    def get(url):
        require(
            re.fullmatch(r"https://[a-z0-9.-]+(?:/[a-zA-Z0-9./_-]*)?", url),
            "Invalid probe URL",
        )
        result = observe(
            request,
            "GET",
            url,
            redirect=False,
            retries=False,
            timeout=10,
            headers={"Accept-Encoding": "identity"},
        )

        if result.status in (408, 429, 500, 502, 503, 504):
            raise TransientRead("Probe unavailable")
        return result

    def challenged(url):
        result = get(url)
        location = urlsplit(result.headers.get("Location", ""))
        return (
            result.status in (302, 303, 307)
            and result.data == b""
            and location.scheme == "https"
            and "https://" + location.netloc == login
            and location.path == os.environ["LOGIN_PATH"]
        )

    def fetch(url):
        result = get(url)
        return result.status, result.data

    return EdgeChecks(
        arn,
        os.environ["INACTIVE_CANARY"],
        os.environ["PREVIEW_CANARY"],
        challenged,
        fetch,
    )


def resources():
    require(
        not any(
            os.getenv(k)
            for k in (
                "LOCAL_RESUME_PDF",
                "LOCAL_AUTHOR_MODE",
                "LOCAL_STATIC_SITE",
                "PRIVATE_EDITOR",
                "DYNAMODB_ENDPOINT_URL",
            )
        ),
        "Separate runner required",
    )
    arn = os.environ["READER_PRODUCTION_ARN"]
    region = arn.split(":")[3]
    app = arn.split(":app/")[1].split("/")[0]
    config = Config(
        retries={"total_max_attempts": 1}, ignore_configured_endpoint_urls=True
    )
    client = boto3.client("amplifygen3", region_name=region, config=config)
    table = boto3.resource("dynamodb", region_name=region, config=config).Table(
        os.environ["RELEASE_TABLE"]
    )
    reader = Reader(
        client,
        app,
        arn,
        os.environ["READER_GROUP"],
        observer(arn, urllib3.PoolManager().request),
        instance=os.environ["READER_INSTANCE"],
    )
    return table, reader


MAX_ATTEMPTS = 12


def wake(record):
    if record["eventSource"] == "aws:sqs":
        message = json.loads(record["body"])
        return message["release"], message["step"]
    change = record["dynamodb"]
    image = change.get("NewImage", {})
    if (
        change["Keys"] == {"PK": {"S": "SITE"}, "SK": {"S": "PUBLICATION"}}
        and image.get("revision") == {"N": "0"}
        and image.get("state") == {"S": "pending"}
    ):
        return image["release_id"]["S"], 0
    return None


def deliver(table, reader, release, step):
    job = table.get_item(Key=site.HEAD, ConsistentRead=True).get("Item", {})
    if (
        job.get("state") != "pending"
        or job["release_id"] != release
        or job.get("next_step", 0) != step
    ):
        return "idle"

    # Spend budget before work. A crash leaves the same step retryable.
    attempt = job.get("attempts", 0) + 1
    if attempt <= MAX_ATTEMPTS:
        table.update_item(
            Key=site.HEAD,
            ConditionExpression="release_id = :id AND #r = :old AND #s = :pending",
            UpdateExpression="SET touched = :now ADD attempts :one, #r :one",
            ExpressionAttributeNames={"#s": "state", "#r": "revision"},
            ExpressionAttributeValues={
                ":id": release, ":old": job["revision"], ":pending": "pending",
                ":one": 1, ":now": int(time()),
            },
        )
        result = run(table, reader, release)
        if result != "pending":
            return result

    values = {":id": release, ":pending": "pending", ":attempt": min(attempt, MAX_ATTEMPTS)}
    if attempt >= MAX_ATTEMPTS:
        update = "SET #s = :error"
        values[":error"] = "error"
        result = "exhausted"
    else:
        # Serialize both mappings with reserved concurrency one. A failed
        # send/checkpoint raises so the source retries this same step.
        boto3.client("sqs", config=Config(retries={"total_max_attempts": 1})).send_message(
            QueueUrl=os.environ["CHECK_QUEUE"],
            MessageBody=json.dumps({"release": release, "step": step + 1}),
        )
        update = "SET next_step = :next"
        values[":next"] = step + 1
    table.update_item(
        Key=site.HEAD,
        ConditionExpression="release_id = :id AND attempts = :attempt AND #s = :pending",
        UpdateExpression=update,
        ExpressionAttributeNames={"#s": "state"},
        ExpressionAttributeValues=values,
    )
    return result


def handler(event, context):
    try:
        record, = event["Records"]  # Both mappings use batch size one.
        signal = wake(record)
        return deliver(*resources(), *signal) if signal else "idle"
    except Exception:
        raise RuntimeError("Delivery unconfirmed. Inspect current release.") from None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--release")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--renew-upload", action="store_true")
    mode.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    try:
        table, reader = resources()
        result = run(
            table,
            reader,
            args.release,
            renew_upload=args.renew_upload,
            retry_failed=args.retry_failed,
        )
        print(result)
        if result == "pending":
            raise SystemExit(2)
    except Exception:  # noqa: BLE001 - never print presigned URLs or SDK errors
        raise SystemExit(
            "Delivery unconfirmed. Inspect release and routing before retry."
        ) from None


if __name__ == "__main__":
    main()
