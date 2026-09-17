from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class AzureEnvironment(BaseModel):
    subscription_id: Optional[str] = None
    resource_group: Optional[str] = None
    function_app_name: Optional[str] = None
    key_vault_uri: Optional[str] = None
    storage_account_uri: Optional[str] = None
    region: Optional[str] = None
    # spec phase-3/06 unit A6: the Log Analytics workspace a KQL query targets for the
    # Azure Monitor / App Insights observability adapter.
    log_analytics_workspace_id: Optional[str] = None


class AwsEnvironment(BaseModel):
    region: Optional[str] = None
    lambda_arn: Optional[str] = None
    api_gateway_url: Optional[str] = None
    secrets_manager_arn: Optional[str] = None


class GcpEnvironment(BaseModel):
    region: Optional[str] = None
    function_url: Optional[str] = None
    secret_manager_project: Optional[str] = None


class TenantEnvironment(BaseModel):
    """Cloud environment credentials and endpoints for a tenant."""

    tenant_id: str
    cloud_provider: Literal["azure", "aws", "gcp"] = "azure"
    azure: Optional[AzureEnvironment] = None
    aws: Optional[AwsEnvironment] = None
    gcp: Optional[GcpEnvironment] = None


class TenantConfig(BaseModel):
    """Per-tenant registry entry for Model B webhook processing."""

    tenant_id: str
    github_installation_id: Optional[int] = None
    repos: List[str] = Field(default_factory=list)
    codebase_map_uri: Optional[str] = None
    constitution_uri: Optional[str] = None
    environment: Optional[TenantEnvironment] = None
    # phase-2/03 (Ticketing Intake) — ADO Boards service hooks identify the source project
    # by name, not organization (the org name isn't in the webhook body), so lookup keys off
    # `ado_project` and `ado_organization` is carried along for `ado_boards.get_ticket()`.
    ado_organization: Optional[str] = None
    ado_project: Optional[str] = None
    # unit R19 tasks/05 (VD11): the org's connected repos, keyed parallel to `repos` —
    # lets the ADO webhook resolve a repo connection to clone against without a live DB
    # query in the request path (ADR 0059/0060's rule): both lists are read from the
    # same cached tenant-config fetch `repos` already is.
    repo_connection_ids: List[str] = Field(default_factory=list)
