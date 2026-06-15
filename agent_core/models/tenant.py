from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class AzureEnvironment(BaseModel):
    subscription_id: Optional[str] = None
    resource_group: Optional[str] = None
    function_app_name: Optional[str] = None
    key_vault_uri: Optional[str] = None
    storage_account_uri: Optional[str] = None
    region: Optional[str] = None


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
    deployment_model: Literal["A", "B", "A-prime"] = "B"
    github_installation_id: int
    repos: List[str] = Field(default_factory=list)
    codebase_map_uri: Optional[str] = None
    constitution_uri: Optional[str] = None
    environment: Optional[TenantEnvironment] = None
