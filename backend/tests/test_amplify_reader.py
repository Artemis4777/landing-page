import io
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from test_private_edits import (
    OLD,
    PATH,
    blog,  # noqa: F401
    url,
)

from app import static_site as site
from app.amplify_reader import Pending, Reader
from app.reader_edges import EdgeChecks

ARN = "arn:aws:amplifygen3:us-east-1:000000000000:app/reader/environment/production"


def test_publish_recover_and_withdraw(blog, monkeypatch, tmp_path):  # noqa: F811
    if not (site.BACKEND.parent / "frontend/node_modules/tsx").exists():
        pytest.skip("Install frontend dependencies to test the renderer")
    api, table = blog
    monkeypatch.setenv("LOCAL_AUTHOR_MODE", "true")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://127.0.0.1:8001")
    monkeypatch.setenv("LOCAL_STATIC_SITE", "true")
    monkeypatch.setattr(site, "ROOT", tmp_path)

    client, observer, web, scopes, alias = provider()
    archives = []

    def ticket(ZipUpload):
        return {
            "SourceUploadId": str(len(archives)),
            "ZipUpload": dict(ZipUpload, UploadUrl="unused"),
        }

    client.create_source_upload.side_effect = ticket

    def upload(_, data, digest):
        archives.append(ZipFile(io.BytesIO(data)))
        client.get_source_upload.return_value = {
            "SourceUploadId": str(len(archives) - 1),
            "SizeInBytes": len(data),
            "ZipUpload": {"Digest": digest},
        }
        if len(archives) == 1:
            raise TimeoutError

    def deploy(**request):
        result = dict(request, DeploymentId=str(len(archives)), Status="SUCCEEDED")
        client.get_deployment.return_value = result
        if len(archives) == 1:
            client.list_deployments_for_environment.side_effect = [
                {"Deployments": []},
                {"Deployments": [], "NextToken": "more"},
                {"Deployments": [result]},
            ]
            raise TimeoutError
        return result

    client.create_deployment.side_effect = deploy

    def promote(**request):
        alias["RoutingConfig"] = request["RoutingConfig"]
        if len(archives) == 1:
            raise TimeoutError

    client.update_alias_routing.side_effect = promote

    def run(release):
        return Reader(client, "reader", ARN, "team", observer, upload).publish(
            table, release
        )

    draft = api.post(PATH, json=OLD).json()
    live = api.post(url(draft, "/publish")).json()
    first = site.publication_status(table)["release_id"]
    observer.gates_effective.return_value = True
    for name in scopes:
        with monkeypatch.context() as patch:
            patch.setitem(scopes, name, "UNSUPPORTED")
            with pytest.raises(Pending):
                run(first)
    with monkeypatch.context() as patch:
        patch.setitem(
            web["EnvironmentAliasConfig"], "RoutingMode", "AUTO_ROUTE_TO_LATEST"
        )
        with pytest.raises(Pending):
            run(first)
    observer.gates_effective.return_value = False
    with pytest.raises(Pending):
        run(first)
    client.create_source_upload.assert_not_called()
    observer.gates_effective.return_value = True
    with pytest.raises(TimeoutError):
        run(first)
    with pytest.raises(TimeoutError):
        run(first)
    with pytest.raises(Pending, match="creation"):
        run(first)
    client.get_deployment.return_value["Status"] = "IN_PROGRESS"
    with pytest.raises(Pending, match="Deployment pending"):
        run(first)
    client.update_alias_routing.assert_not_called()
    client.get_deployment.return_value["Status"] = "SUCCEEDED"
    with pytest.raises(TimeoutError):
        run(first)
    client.list_deployments_for_environment.side_effect = None
    client.list_deployments_for_environment.return_value = {
        "Deployments": [client.get_deployment.return_value]
    }
    observer.serving.return_value = False
    with pytest.raises(Pending, match="visibility"):
        run(first)
    observer.serving.return_value = True
    assert run(first) == run(first) == "1"
    client.create_source_upload.assert_called_once()
    client.create_deployment.assert_called_once()
    client.update_alias_routing.assert_called_once()
    slug = "blog/first/index.html"
    assert b"Old text" in archives[0].read(slug)
    assert api.post(url(live, "/unpublish")).status_code == 200
    second = site.publication_status(table)["release_id"]
    assert run(second) == "2"
    assert set(archives[1].namelist()) == {"index.html", "blog/index.html", "site.css"}
    with pytest.raises(Pending, match="Superseded"):
        run(first)
    assert alias["RoutingConfig"] == [{"DeploymentId": "2", "Weight": 100}]
    assert len(archives) == 2


def test_current_and_historical_urls(tmp_path):
    previous = tmp_path / "release-old/blog/first"
    previous.mkdir(parents=True)
    (previous / "index.html").write_bytes(b"withdrawn")
    root = tmp_path / "release-new"
    (root / "blog").mkdir(parents=True)
    for name in ("index.html", "site.css", "blog/index.html"):
        (root / name).write_bytes(b"new")

    public = "https://reader.invalid"
    old = "https://old.invalid/blog/first"
    stale = {public + "/blog/first", old}

    def fetch(url):
        if url in stale:
            return 200, b"withdrawn"
        if "/blog/first" in url or url.endswith("/resume.pdf"):
            return 404, b""
        return 200, b"new"

    checks = EdgeChecks(
        ARN,
        "https://inactive.invalid",
        "https://preview.invalid",
        lambda url: url not in stale,
        fetch,
        (public,),
    )
    history = [
        {"DeploymentId": "old", "DomainName": "old.invalid", "Status": "SUCCEEDED"},
        {"DeploymentId": "new", "Status": "SUCCEEDED"},
    ]

    def serving():
        return checks.serving(
            {"Url": "https://production.invalid"}, history[1], root, history
        )

    assert checks.gates_effective(ARN)
    assert not serving()
    stale.remove(public + "/blog/first")
    assert not serving()
    stale.remove(old)
    assert serving()
    stale.add(public + "/resume.pdf")
    assert not serving()


def provider():
    client, observer = Mock(), Mock()
    client.meta.config.retries = {"total_max_attempts": 1}
    client.get_app.return_value = {"AppName": "reader"}
    client.get_identity_provider_config.return_value = {
        "AppName": "reader",
        "Status": "ACTIVE",
        "IdentityProviderConfig": {"IamIdentityCenter": {"GroupId": "team"}},
    }
    web = {
        "EnvironmentAliasConfig": {"RoutingMode": "MANUAL"},
        "SkewProtectionConfig": {"Status": "DISABLED"},
    }

    def environment(EnvironmentName, **kwargs):
        return dict(
            kwargs,
            EnvironmentName=EnvironmentName,
            Type=EnvironmentName.upper(),
            EnvironmentArn=ARN.replace("production", EnvironmentName),
            EnvironmentRolePermissionMode="SCOPED",
            Web=web,
        )

    client.get_environment.side_effect = environment
    scopes = {"production": "NON_ACTIVE_DEPLOYMENTS", "preview": "ALL_DEPLOYMENTS"}

    def gate(**target):
        return dict(
            target,
            ProviderType="IAM_IDENTITY_CENTER",
            Status="ENABLED",
            Scope=scopes[target["EnvironmentName"]],
        )

    client.get_access_control.side_effect = gate
    alias = {
        "AliasName": "production",
        "AliasArn": ARN + "/alias/production",
        "Type": "ENVIRONMENT",
    }
    client.list_aliases.return_value = {"Aliases": [alias]}
    client.get_alias.return_value = alias
    observer.custom_origins = ()
    client.list_domain_associations_for_app.return_value = {"DomainAssociations": []}
    return client, observer, web, scopes, alias
