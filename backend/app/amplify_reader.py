"""Shared manual promotion adapter. Never invoked by the author API."""

import json
import os
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import urllib3
from botocore.exceptions import (
    ClientError,
    ConnectionClosedError,
    EndpointConnectionError,
    ReadTimeoutError,
    ConnectTimeoutError,
)

from app import static_site as site
from app.reader_artifact import artifact
from app.reader_edges import EdgeChecks


class Pending(RuntimeError):
    """Retry the same committed release after inspecting the reported condition."""


class Building(Pending):
    """The provider reports work in progress."""


class TransientRead(Pending):
    """Observation unavailable. No safety check has passed."""


def observe(method, *args, **kwargs):
    """Only wrap reads. A timed-out mutation may already have succeeded."""
    try:
        return method(*args, **kwargs)
    except ClientError as exc:
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        code = exc.response["Error"]["Code"]
        if status not in (429, 500, 502, 503, 504) and code not in (
            "Throttling", "ThrottlingException", "ProvisionedThroughputExceededException",
        ):
            raise
        raise TransientRead("Read unavailable") from exc
    except (
        TimeoutError, ConnectTimeoutError, ReadTimeoutError, ConnectionClosedError,
        EndpointConnectionError, urllib3.exceptions.TimeoutError, urllib3.exceptions.ProtocolError,
    ) as exc:
        raise TransientRead("Read unavailable") from exc


def require(ok, message):
    if not ok:
        raise Pending(message)


def put_zip(url: str, data: bytes, digest: str):
    require(urlsplit(url).scheme == "https", "Expected HTTPS upload")
    response = urllib3.PoolManager().request(
        "PUT",
        url,
        body=data,
        retries=False,
        redirect=False,
        timeout=60,
        headers={"Content-Type": "application/zip", "x-amz-checksum-sha256": digest},
    )
    require(200 <= response.status < 300, "Upload unconfirmed")


@dataclass
class Reader:
    client: Any
    app: str
    production_arn: str
    group_id: str
    observer: EdgeChecks
    upload: Any = put_zip
    instance: str | None = None
    remember: Any = None

    @property
    def target(self):
        return {"AppName": self.app, "EnvironmentName": "production"}

    def preflight(self):
        require(
            self.client.meta.config.retries.get("total_max_attempts") == 1,
            "Disable implicit SDK write retries",
        )
        app = observe(self.client.get_app, AppName=self.app)
        require(
            app["AppName"] == self.app
            and not app.get("SourceConfig")
            and not app.get("Backend"),
            "Expected a dedicated upload-only app",
        )
        if self.remember:
            require(
                app["AppArn"] == self.production_arn.split("/environment/")[0]
                and self.instance,
                "Expected pinned reader and team",
            )
            self.alias()
        provider = observe(self.client.get_identity_provider_config, AppName=self.app)
        team = provider["IdentityProviderConfig"].get("IamIdentityCenter", {})
        require(
            provider["AppName"] == self.app
            and provider["Status"] == "ACTIVE"
            and self.group_id
            and team.get("GroupId") == self.group_id
            and (
                self.instance is None
                or (self.instance and team.get("InstanceArn") == self.instance)
            ),
            "Identity Center team unavailable",
        )
        for name, scope in (
            ("production", "NON_ACTIVE_DEPLOYMENTS"),
            ("preview", "ALL_DEPLOYMENTS"),
        ):
            target = dict(self.target, EnvironmentName=name)
            env = observe(self.client.get_environment, **target)
            gate = observe(self.client.get_access_control, **target)
            web = env["Web"]
            require(
                env.items() >= target.items()
                and env["Type"] == name.upper()
                and env["EnvironmentArn"]
                == self.production_arn.removesuffix("/production") + "/" + name
                and self.production_arn.endswith(
                    f":app/{self.app}/environment/production"
                )
                and env["EnvironmentRolePermissionMode"] == "SCOPED"
                and not env.get("SourceConfig")
                and not env.get("Backend")
                and web["EnvironmentAliasConfig"]["RoutingMode"] == "MANUAL"
                and web["SkewProtectionConfig"]["Status"] == "DISABLED"
                and env.get("GradualRolloutConfig", {})
                .get("PresetConfig", {})
                .get("Preset", "ALL_AT_ONCE")
                == "ALL_AT_ONCE",
                "Unsafe environment settings",
            )
            require(
                gate.items() >= target.items()
                and gate["Status"] == "ENABLED"
                and gate["ProviderType"] == "IAM_IDENTITY_CENTER"
                and gate["Scope"] == scope,
                "Access control unconfirmed",
            )
        require(
            self.observer.gates_effective(self.production_arn) is True,
            "Anonymous gate checks required",
        )

    def pages(self, method, key, *, app_only=False):
        options = {}
        while True:
            target = {"AppName": self.app} if app_only else self.target
            page = observe(method, **target, **options)
            yield from page[key]
            if not page.get("NextToken"):
                return
            options = {"NextToken": page["NextToken"]}

    def alias(self):
        aliases = list(self.pages(self.client.list_aliases, "Aliases"))
        require(
            len(aliases) == 1 and aliases[0]["Type"] == "ENVIRONMENT",
            "Expected one production environment alias",
        )
        alias = observe(self.client.get_alias, **self.target, AliasName=aliases[0]["AliasName"])
        require(
            alias["Type"] == "ENVIRONMENT"
            and alias["AliasArn"]
            == self.production_arn + "/alias/" + alias["AliasName"]
            and not alias.get("GradualRolloutState")
            and alias.get("GradualRolloutConfig", {})
            .get("PresetConfig", {})
            .get("Preset", "ALL_AT_ONCE")
            == "ALL_AT_ONCE",
            "Unexpected routing",
        )
        domains = list(
            self.pages(
                self.client.list_domain_associations_for_app,
                "DomainAssociations",
                app_only=True,
            )
        )
        require(
            {"https://" + d["DomainName"] for d in domains}
            == set(self.observer.custom_origins)
            and all(
                d["DomainStatus"] == "ACTIVE"
                and d["Routing"]["alias"]["AliasArn"] == alias["AliasArn"]
                for d in domains
            ),
            "Domain inventory or DNS unconfirmed",
        )
        return alias

    def publish(self, table, release_id: str):
        require(os.getenv("LOCAL_STATIC_SITE") == "true", "Static publishing disabled")
        with site.site_lock():

            def eligible():
                head = site.publication_status(table)
                require(
                    head.get("release_id") == release_id and head["state"] == "active",
                    "Superseded or locally pending release",
                )
                return head

            head = eligible()
            directory = site.ROOT / release_id
            require(
                site.fingerprint(directory) == head["fingerprint"],
                "Rebuild changed files",
            )
            path = site.ROOT / "reader.json"
            state = json.loads(path.read_text()) if path.exists() else {}

            def save(**changes):
                candidate = {**state, **changes}
                temp = path.with_suffix(".tmp")
                temp.write_text(json.dumps(candidate))
                temp.replace(path)
                state.update(changes)

            return self.deliver(directory, release_id, state, save, eligible)

    def deliver(self, directory, release_id, state, save, eligible):
        data, digest = artifact(directory)
        require(
            state.get("target", self.production_arn) == self.production_arn,
            "Runner already bound to another environment",
        )
        self.preflight()
        if state.get("release") != release_id:
            if state.get("promoting"):
                require(
                    self.alias().get("RoutingConfig") == state["promoting"],
                    "Reconcile previous routing request first",
                )
            state.clear()
            state.update(
                {
                    "target": self.production_arn,
                    "release": release_id,
                    "digest": digest,
                }
            )
        require(state["digest"] == digest, "Artifact changed")

        label = f"{release_id} {digest}"
        if not state.get("deployment"):
            if state.get("creating"):
                matches = [
                    d
                    for d in self.pages(
                        self.client.list_deployments_for_environment, "Deployments"
                    )
                    if d.get("Description") == label
                    and d["SourceConfig"]
                    .get("ManualUploadSource", {})
                    .get("SourceUploadId")
                    == state["source"]
                ]
                require(len(matches) == 1, "Deployment creation still uncertain")
                save(deployment=matches[0]["DeploymentId"])
            else:
                if not state.get("source"):
                    require(
                        not state.get("requesting"),
                        "Lost upload ticket. Rebuild from committed posts.",
                    )
                    save(requesting=True)
                    ticket = self.client.create_source_upload(
                        ZipUpload={"Digest": digest}
                    )
                    save(source=ticket["SourceUploadId"])
                    self.preflight()
                    eligible()
                    self.upload(ticket["ZipUpload"]["UploadUrl"], data, digest)
                remote = observe(self.client.get_source_upload, SourceUploadId=state["source"])
                require(
                    remote["SourceUploadId"] == state["source"]
                    and remote["ZipUpload"]["Digest"] == digest
                    and remote["SizeInBytes"] == len(data),
                    "Upload unconfirmed",
                )
                self.preflight()
                eligible()
                save(creating=True)
                result = self.client.create_deployment(
                    **self.target,
                    Description=label,
                    SourceConfig={
                        "ManualUploadSource": {
                            "SourceUploadId": state["source"],
                            "SourceType": "PREBUILT_ARTIFACT",
                        }
                    },
                )
                save(deployment=result["DeploymentId"])

        deployment = observe(self.client.get_deployment,
            **self.target, DeploymentId=state["deployment"]
        )
        require(
            deployment.items() >= self.target.items()
            and deployment["DeploymentId"] == state["deployment"]
            and deployment["Description"] == label
            and deployment["SourceConfig"]["ManualUploadSource"]
            == {
                "SourceUploadId": state["source"],
                "SourceType": "PREBUILT_ARTIFACT",
            },
            "Unexpected deployment identity",
        )
        if deployment["Status"] in ("QUEUED", "IN_PROGRESS"):
            raise Building("Deployment pending")
        require(deployment["Status"] == "SUCCEEDED", "Deployment failed")
        if self.remember:
            require(deployment.get("DomainName"), "Deployment hostname missing")
            self.remember(deployment)
        route = [{"DeploymentId": state["deployment"], "Weight": 100}]
        alias = self.alias()
        if self.remember and alias.get("RoutingConfig") == route:
            require(
                state.get("promoting") == route or state.get("routed"),
                "Unexpected activation outside runner",
            )
        if alias.get("RoutingConfig") != route:
            require(
                not state.get("promoting")
                and not state.get("confirmed")
                and not state.get("routed"),
                "Routing uncertain or drifted",
            )
            self.preflight()
            if self.remember:
                require(
                    all(
                        self.observer.challenged(
                            "https://" + deployment["DomainName"] + path
                        )
                        is True
                        for path in self.observer.pages(directory)
                    ),
                    "Candidate URL accessible before promotion",
                )
            eligible()
            save(promoting=route)
            self.client.update_alias_routing(
                **self.target, AliasName=alias["AliasName"], RoutingConfig=route
            )
            alias = self.alias()
        require(alias.get("RoutingConfig") == route, "Routing pending")
        if state.get("promoting"):
            save(promoting=None, routed=True)
        self.preflight()
        require(
            self.observer.serving(
                alias,
                deployment,
                directory,
                list(
                    self.pages(
                        self.client.list_deployments_for_environment, "Deployments"
                    )
                ),
            )
            is True,
            "Edge visibility unconfirmed",
        )
        eligible()
        require(self.alias().get("RoutingConfig") == route, "Routing changed")
        save(promoting=None, confirmed=True)
        return state["deployment"]
