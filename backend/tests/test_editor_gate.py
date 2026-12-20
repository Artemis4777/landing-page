from unittest.mock import Mock

import pytest

from scripts.check_editor import check


def test_editor_requires_both_all_deployment_gates():
    client = Mock()
    arn = "arn:aws:amplifygen3:us-east-1:123456789012:app/editor"
    client.get_app.return_value = dict(AppArn=arn)
    team = dict(GroupId="owner", InstanceArn="instance")
    client.get_identity_provider_config.return_value = dict(
        AppName="editor", Status="ACTIVE", IdentityProviderConfig=dict(IamIdentityCenter=team)
    )
    names = ["preview", "production"]
    client.list_environments.return_value = dict(Environments=[dict(EnvironmentName=n) for n in names])
    scopes = dict.fromkeys(names, "ALL_DEPLOYMENTS")
    client.get_access_control.side_effect = lambda **t: dict(
        **t, Status="ENABLED", Scope=scopes[t["EnvironmentName"]], ProviderType="IAM_IDENTITY_CENTER"
    )

    def environment(AppName, EnvironmentName):
        return dict(
            AppName=AppName, EnvironmentName=EnvironmentName, Type=EnvironmentName.upper(),
            EnvironmentArn=arn + "/environment/" + EnvironmentName,
            EnvironmentRoleArn=EnvironmentName + "-role",
            EnvironmentRolePermissionMode="FULL" if EnvironmentName == "production" else "SCOPED",
            Web=dict(EnvironmentAliasConfig=dict(RoutingMode="MANUAL"),
                     SkewProtectionConfig=dict(Status="DISABLED")),
        )

    client.get_environment.side_effect = environment
    args = client, arn + "/environment/production", "instance", "owner", "production-role"
    check(*args)
    for name in names:
        scopes[name] = "NON_ACTIVE_DEPLOYMENTS"
        with pytest.raises(RuntimeError):
            check(*args)
        scopes[name] = "ALL_DEPLOYMENTS"
    team["GroupId"] = "other"
    with pytest.raises(RuntimeError):
        check(*args)
