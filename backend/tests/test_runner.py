import io
import json
from pathlib import Path
from unittest.mock import Mock
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from types import SimpleNamespace
from urllib.parse import urlsplit
from urllib.request import urlopen
from zipfile import ZipFile

import boto3
import botocore.session
import pytest
import urllib3
from botocore import xform_name
from botocore.validate import validate_parameters
from test_amplify_reader import ARN, provider
from test_private_edits import NEW, OLD, PATH, blog, url  # noqa: F401

from app import runner
from test_resume import blank_pdf


def test_hosted_entry_points(blog, monkeypatch, capsys, tmp_path):  # noqa: F811
    api, _ = blog
    table = boto3.resource("dynamodb").create_table(
        TableName="releases",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": k, "AttributeType": "S"} for k in ("PK", "SK")
        ],
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
    )
    for name, value in {
        "PRIVATE_EDITOR": "true",
        "RELEASE_TABLE": table.name,
        "READER_PRODUCTION_ARN": ARN,
        "READER_INSTANCE": "instance",
        "READER_GROUP": "team",
        "LOGIN_ORIGIN": "https://login.invalid",
        "LOGIN_PATH": "/sign-in",
        "INACTIVE_CANARY": "https://inactive.invalid",
        "PREVIEW_CANARY": "https://preview.invalid",
    }.items():
        monkeypatch.setenv(name, value)

    client, _, _, _, alias = provider()
    client.get_identity_provider_config.return_value["IdentityProviderConfig"][
        "IamIdentityCenter"
    ]["InstanceArn"] = "instance"
    client.get_app.return_value["AppArn"] = ARN.split("/environment/")[0]
    alias["Url"] = "https://reader.invalid"
    archives, history = {}, []
    client.list_deployments_for_environment.return_value = {"Deployments": history}
    failures = set()

    def ticket(ZipUpload):
        return {
            "SourceUploadId": str(len(archives) + 1),
            "ZipUpload": dict(ZipUpload, UploadUrl="https://upload.invalid"),
        }

    def deploy(**kwargs):
        key = kwargs["SourceConfig"]["ManualUploadSource"]["SourceUploadId"]
        result = dict(
            kwargs,
            DeploymentId=key.zfill(10),
            DomainName=key.zfill(10) + ".invalid",
            Status="SUCCEEDED",
        )
        history.append(result)
        client.get_deployment.return_value = result
        return result

    def promote(**kwargs):
        alias["RoutingConfig"] = kwargs["RoutingConfig"]
        if "response" in failures:
            raise TimeoutError

    client.create_source_upload.side_effect = ticket
    client.create_deployment.side_effect = deploy
    client.update_alias_routing.side_effect = promote

    def request(self, method, target, **kwargs):
        assert kwargs["redirect"] is kwargs["retries"] is False
        if method == "PUT":
            if "upload" in failures:
                raise TimeoutError
            key = str(len(archives) + 1)
            data = kwargs["body"]
            archives[key] = ZipFile(io.BytesIO(data))
            client.get_source_upload.return_value = {
                "SourceUploadId": key,
                "SizeInBytes": len(data),
                "ZipUpload": {"Digest": kwargs["headers"]["x-amz-checksum-sha256"]},
            }
            return SimpleNamespace(status=200)
        if "unavailable" in failures:
            return SimpleNamespace(status=503)
        parts = urlsplit(target)
        active = alias.get("RoutingConfig", [{}])[0].get("DeploymentId", "none")
        if parts.hostname not in ("reader.invalid", active + ".invalid"):
            if "leak" in failures and parts.hostname == "0000000001.invalid":
                return SimpleNamespace(status=200, data=b"stale", headers={})
            return SimpleNamespace(
                status=302,
                data=b"",
                headers={"Location": "https://login.invalid/sign-in?state=fixture"},
            )
        path = parts.path.strip("/")
        if not path.endswith((".css", ".html", ".pdf")):
            path = (path + "/" if path else "") + "index.html"
        try:
            return SimpleNamespace(
                status=200, data=archives[active.lstrip("0")].read(path)
            )
        except KeyError:
            return SimpleNamespace(status=404, data=b"")

    monkeypatch.setattr(urllib3.PoolManager, "request", request)

    s3 = boto3.client("s3")
    bucket = "private-sources"
    s3.create_bucket(Bucket=bucket)
    s3.put_bucket_versioning(Bucket=bucket, VersioningConfiguration={"Status": "Enabled"})

    def supply(data):
        return s3.put_object(Bucket=bucket, Key="public/resume.pdf", Body=data,
                             ContentType="application/pdf")["VersionId"]

    monkeypatch.setenv("RESUME_BUCKET", bucket)
    monkeypatch.setenv("RESUME_VERSION", supply(blank_pdf()))
    newer = supply(blank_pdf(200))
    s3.put_object(Bucket=bucket, Key="public/other.pdf", Body=b"Secret")
    queue = Mock()
    monkeypatch.setenv("CHECK_QUEUE", "fake")

    def stream(release, revision=0):
        return {"eventSource": "aws:dynamodb", "dynamodb": {
            "Keys": {"PK": {"S": "SITE"}, "SK": {"S": "PUBLICATION"}},
            "NewImage": {"release_id": {"S": release}, "revision": {"N": str(revision)},
                         "state": {"S": "pending"}},
        }}

    def execute(*args, fail=False, automatic=False, record=None):
        if automatic and not record:
            record = stream(status().get("release_id", "absent"))
        with monkeypatch.context() as patch:
            patch.delenv("PRIVATE_EDITOR")
            patch.setattr(sys, "argv", ["runner", *args])
            patch.setattr(
                boto3,
                "client",
                lambda name, **kwargs: {"amplifygen3": client, "s3": s3, "sqs": queue}[name],
            )
            if automatic:
                return runner.handler({"Records": [record]}, None)
            if fail:
                with pytest.raises(SystemExit, match="unconfirmed"):
                    runner.main()
            else:
                runner.main()
                assert "confirmed" in capsys.readouterr().out

    def status():
        return api.get(PATH + "/release").json()

    template = (Path(__file__).parents[2] / "infra/runner.yaml").read_text()
    assert "AWS::Scheduler" not in template
    pattern = json.loads("{" + template.split("Pattern: '{")[1].split("'")[0])

    def matches(rule, event):
        if isinstance(rule, list):
            return event in rule
        return all(k in event and matches(v, event[k]) for k, v in rule.items())

    def actual_event():
        from boto3.dynamodb.types import TypeSerializer

        head = table.get_item(Key=runner.site.HEAD)["Item"]
        event = stream(head["release_id"])
        event["dynamodb"]["NewImage"] = TypeSerializer().serialize(head)["M"]
        return event

    discarded = api.post(PATH, json=OLD).json()
    assert api.delete(url(discarded)).status_code == 204
    assert not table.scan()["Items"]
    assert not client.method_calls
    draft = api.post(PATH, json=OLD).json()
    assert status() == {"state": "idle"}
    live = api.post(url(draft, "/publish")).json()
    assert matches(pattern, actual_event())
    first = status()["release_id"]
    assert status()["state"] == "pending"
    # A delayed stream record can still process a stalled head.
    table.update_item(
        Key=runner.site.HEAD, UpdateExpression="SET touched = :t",
        ExpressionAttributeValues={":t": 1},
    )
    assert status()["state"] == "stalled"
    before = table.scan()["Items"]
    private = api.put(url(live), json=NEW).json()
    assert before == table.scan()["Items"]
    original = client.create_deployment.side_effect

    def building(**kwargs):
        result = original(**kwargs)
        result["Status"] = "IN_PROGRESS"
        return result

    client.create_deployment.side_effect = building
    assert execute(automatic=True, record=stream(first, 1)) == "idle"
    assert not client.method_calls
    queue.send_message.side_effect = TimeoutError
    with pytest.raises(RuntimeError, match="unconfirmed"):
        execute(automatic=True)
    assert not matches(pattern, actual_event())
    queue.send_message.side_effect = None
    assert execute(automatic=True) == "pending"
    assert execute(automatic=True) == "idle"
    follow = {"eventSource": "aws:sqs", "body": queue.send_message.call_args.kwargs["MessageBody"]}
    client.create_deployment.assert_called_once()
    with pytest.raises(SystemExit) as pending:
        execute()
    assert pending.value.code == 2 and status()["state"] == "pending"
    client.update_alias_routing.assert_not_called()
    client.create_deployment.side_effect = original
    execute("--release", first, "--retry-failed", fail=True)
    history[0]["Status"] = "SUCCEEDED"
    assert execute(automatic=True, record=follow) == "confirmed"
    assert execute(automatic=True, record=follow) == "idle"
    assert queue.send_message.call_count == 2
    assert execute(automatic=True) == "idle"
    assert status()["state"] == "confirmed"
    execute()
    client.update_alias_routing.assert_called_once()
    direct = "https://reader.invalid/blog/first"

    def read(target=direct):
        return request(None, "GET", target, redirect=False, retries=False)

    # The fake CDN only has ZIP bytes. The editor cannot serve these reads.
    with monkeypatch.context() as patch:
        patch.setattr(api, "request", lambda *a, **k: pytest.fail("editor stopped"))
        archives["1"].extractall(tmp_path)
        handler = partial(SimpleHTTPRequestHandler, directory=str(tmp_path))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever)
            thread.start()
            try:
                with urlopen(
                    f"http://127.0.0.1:{server.server_port}/blog/first/", timeout=5
                ) as response:
                    body = response.read()
                assert (
                    b"Old text" in body
                    and b"Secret" not in body
                    and b"/api/" not in body
                )
            finally:
                server.shutdown()
                thread.join()

    resume = "https://reader.invalid/resume.pdf"
    assert read(resume).data == blank_pdf()
    assert b'href="/resume.pdf"' in archives["1"].read("index.html")
    assert "other.pdf" not in str(archives["1"].namelist())
    monkeypatch.setenv("RESUME_VERSION", newer)
    hidden = api.post(url(private, "/unpublish")).json()
    assert matches(pattern, actual_event())
    second = status()["release_id"]
    assert execute(automatic=True, record=follow) == "idle"
    assert execute(automatic=True, record=stream(first)) == "idle"
    failures.add("upload")
    with pytest.raises(RuntimeError, match="unconfirmed"):
        execute(automatic=True)
    assert execute(automatic=True) == "idle"
    assert status()["state"] == "error"
    assert b"Old text" in read().data
    failures.clear()
    failures.add("response")
    execute("--release", second, "--renew-upload", fail=True)
    assert read().status == 404
    assert execute(automatic=True) == "idle"
    assert api.post(url(hidden, "/publish")).status_code == 409
    failures.clear()
    failures.add("leak")
    history.pop(0)  # durable hostname inventory still required
    execute(fail=True)
    assert status()["state"] == "error"
    failures.clear()
    execute()
    execute("--release", first, fail=True)
    assert client.update_alias_routing.call_count == 2
    assert read("https://0000000001.invalid/blog/first").status == 302
    assert all(read(direct + s).status == 404 for s in ("", "/", "/index.html"))
    assert read(resume).data == blank_pdf(200)
    monkeypatch.setenv("RESUME_VERSION", "missing")
    live = api.post(url(hidden, "/publish")).json()
    execute(fail=True)
    assert read(resume).data == blank_pdf(200)
    assert client.update_alias_routing.call_count == 2
    monkeypatch.setenv("RESUME_VERSION", "")
    assert execute(automatic=True) == "idle"  # Failed releases require manual recovery.
    execute()
    assert read(resume).status == 404
    assert b"Secret" in read().data
    assert api.delete(url(live)).status_code == 204
    assert matches(pattern, actual_event())
    assert status()["action"] == "delete"
    assert execute(automatic=True) == "confirmed"
    assert read().status == 404

    # Withdraw while the previous worker is inspecting a successful deployment.
    draft = api.post(PATH, json=OLD).json()
    live = api.post(url(draft, "/publish")).json()

    def supersede(**kwargs):
        with monkeypatch.context() as editor:
            editor.setenv("PRIVATE_EDITOR", "true")
            assert api.post(url(live, "/unpublish")).status_code == 200
        return history[-1]

    client.get_deployment.side_effect = supersede
    assert status()["state"] == "pending", (draft, live, status())
    count = client.update_alias_routing.call_count
    with pytest.raises(RuntimeError):
        execute(automatic=True)
    assert client.update_alias_routing.call_count == count
    assert status()["action"] == "unpublish" and status()["state"] == "pending"
    assert read().status == 404

    client.get_deployment.side_effect = None
    current = status()["release_id"]
    client.create_deployment.side_effect = building
    with pytest.raises(SystemExit):
        execute()
    history[-1]["Status"] = "FAILED"
    execute(fail=True)
    assert status()["state"] == "error"
    client.create_deployment.side_effect = original
    execute("--release", current, "--retry-failed")
    assert read().status == 404

    # A crash after claim spends budget even without a journal update.
    live = api.post(url(api.get(PATH).json()[0], "/publish")).json()
    with monkeypatch.context() as crash:
        crash.setattr(runner, "MAX_ATTEMPTS", 1)
        crash.setattr(runner, "run", lambda *args: sys.exit(1))
        with pytest.raises(SystemExit):
            execute(automatic=True)
        assert execute(automatic=True) == "exhausted"
        assert status()["state"] == "error"
        assert execute(automatic=True) == "idle"
    assert api.post(url(live, "/unpublish")).status_code == 200
    assert execute(automatic=True) == "confirmed"
    assert read().status == 404

    def next_check():
        body = queue.send_message.call_args.kwargs["MessageBody"]
        return execute(automatic=True, record={"eventSource": "aws:sqs", "body": body})

    def head():
        return table.get_item(Key=runner.site.HEAD, ConsistentRead=True)["Item"]

    def interrupt_barrier(committed):
        resources = runner.resources
        update = table.update_item

        def interrupt(**kwargs):
            if kwargs["ExpressionAttributeValues"].get(":yes"):
                if committed:
                    update(**kwargs)
                raise TimeoutError
            return update(**kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(runner, "resources", lambda: (table, resources()[1]))
            patch.setattr(table, "update_item", interrupt)
            assert execute(automatic=True) == "pending"

    # Failed before commit. No fallback status write may invent a barrier.
    live = api.post(url(api.get(PATH).json()[0], "/publish")).json()
    count = client.update_alias_routing.call_count
    interrupt_barrier(False)
    assert "promoting" not in head() and not head()["journal"].get("promoting")
    assert client.update_alias_routing.call_count == count
    deployments = len(history)
    assert next_check() == "confirmed"
    assert len(history) == deployments
    assert client.update_alias_routing.call_count == count + 1

    # A withdrawal retries the same deployment and observes a switch whose
    # follow-up read timed out. Neither retry sends a second switch.
    hidden = api.post(url(live, "/unpublish")).json()
    client.get_deployment.side_effect = TimeoutError
    assert execute(automatic=True) == "pending"
    client.get_deployment.side_effect = None
    deployments = len(history)

    def slow_read(**kwargs):
        promote(**kwargs)
        client.get_alias.side_effect = TimeoutError

    client.update_alias_routing.side_effect = slow_read
    assert next_check() == "pending"
    assert head()["promoting"] and head()["journal"]["promoting"]
    assert api.post(url(hidden, "/publish")).status_code == 409
    client.get_alias.side_effect = None
    client.update_alias_routing.side_effect = promote
    assert next_check() == "confirmed"
    assert len(history) == deployments and read().status == 404
    assert client.update_alias_routing.call_count == count + 2

    # Lasting probe outage spends the normal budget and stops.
    live = api.post(url(hidden, "/publish")).json()
    failures.add("unavailable")
    with monkeypatch.context() as patch:
        patch.setattr(runner, "MAX_ATTEMPTS", 2)
        assert execute(automatic=True) == "pending"
        assert next_check() == "exhausted"
        assert next_check() == "idle"
    assert head()["state"] == "error" and head()["attempts"] == 2
    failures.clear()

    # Lost acknowledgement after commit. A read-back cannot authorize a
    # switch, even though this stub knows no request was sent.
    hidden = api.post(url(live, "/unpublish")).json()
    interrupt_barrier(True)
    route = head()["journal"]["promoting"]
    assert route and head()["promoting"]
    with pytest.raises(RuntimeError, match="unconfirmed"):
        next_check()
    assert head()["promoting"] and head()["journal"]["promoting"] == route
    assert api.post(url(hidden, "/publish")).status_code == 409
    assert client.update_alias_routing.call_count == count + 2

    model = botocore.session.get_session().get_service_model("amplifygen3")
    operations = {xform_name(k): k for k in model.operation_names}
    for method, args, kwargs in client.method_calls:
        assert not args
        validate_parameters(
            kwargs, model.operation_model(operations[method]).input_shape
        )
