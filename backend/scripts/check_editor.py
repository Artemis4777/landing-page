"""Read-only preflight for an approved release. No deployment or IAM mutation."""
import argparse
import re

import boto3


def check(client, production_arn, instance, group, role):
    match = re.fullmatch(
        r"(arn:[a-z-]+):amplifygen3:([a-z0-9-]+):(\d{12}):app/([a-z0-9-]+)/environment/production",
        production_arn,
    )
    if not match or not instance or not group or not role:
        raise ValueError("Expected pinned editor identifiers")
    app = match[4]
    info = client.get_app(AppName=app)
    provider = client.get_identity_provider_config(AppName=app)
    listing = client.list_environments(AppName=app)
    names = sorted(e["EnvironmentName"] for e in listing["Environments"])
    if (
        info["AppArn"] != production_arn.split("/environment/")[0]
        or info.get("SourceConfig") is not None or info.get("Backend") is not None
        or listing.get("NextToken") or names != ["preview", "production"]
        or provider["AppName"] != app or provider["Status"] != "ACTIVE"
        or provider["IdentityProviderConfig"] != {
            "IamIdentityCenter": {"InstanceArn": instance, "GroupId": group}
        }
    ):
        raise RuntimeError("Unexpected editor app or provider")
    for name in names:
        target = dict(AppName=app, EnvironmentName=name)
        env = client.get_environment(**target)
        gate = client.get_access_control(**target)
        if (
            not env.items() >= target.items() or not gate.items() >= target.items()
            or env["EnvironmentArn"] != production_arn.removesuffix("production") + name
            or env["Type"] != name.upper()
            or env.get("SourceConfig") is not None or env.get("Backend") is not None
            or env["Web"]["EnvironmentAliasConfig"]["RoutingMode"] != "MANUAL"
            or env["Web"]["SkewProtectionConfig"]["Status"] != "DISABLED"
            or env["EnvironmentRolePermissionMode"] != ("FULL" if name == "production" else "SCOPED")
            or (env["EnvironmentRoleArn"] == role) != (name == "production")
            or gate["ProviderType"] != "IAM_IDENTITY_CENTER"
            or gate["Scope"] != "ALL_DEPLOYMENTS" or gate["Status"] != "ENABLED"
        ):
            raise RuntimeError("Editor environment or gate unconfirmed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("production_arn", "instance", "group", "role"):
        parser.add_argument(key)
    args = parser.parse_args()
    check(boto3.client("amplifygen3"), **vars(args))
