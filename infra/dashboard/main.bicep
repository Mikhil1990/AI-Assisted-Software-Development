// Dashboard/API deployment: agent_monitoring served as a single-process container on
// Azure App Service, at app.vyomgrid.com. Reuses rg-vyomgrid-prod (already hosts the
// vyomgrid.com marketing site). See docs/status/... entry from the deploy session for context.

@description('Base name used to derive resource names (App Service, plan, Key Vault, App Insights).')
param baseName string = 'vyomgrid-dashboard'

@description('Region for all resources in this file — must match rg-vyomgrid-prod (centralindia).')
param location string = resourceGroup().location

@description('Public GHCR image reference, e.g. ghcr.io/mikhil1990/agent-monitoring-dashboard:latest. Deploys a placeholder Microsoft quickstart image until the first CI push publishes the real one.')
param containerImage string = 'DOCKER|mcr.microsoft.com/appsvc/staticsite:latest'

@description('OIDC issuer URL for the hosted auth boundary (non-secret). ADR 0043: Auth0 is the identity provider for app.vyomgrid.com. No code names Auth0 — this is the configured OIDC value only.')
param oidcIssuer string = 'https://vyomgrid.eu.auth0.com/'

@description('OIDC client ID for the hosted auth boundary (non-secret). The vyomgrid-prod Auth0 Regular Web Application (callback https://app.vyomgrid.com/auth/callback).')
param oidcClientId string = '9Vq7FcTtwJ0ndzu2x4df5MLCJq5ZrGYN'

@description('OIDC client secret — stored in Key Vault, passed in at deploy time, never committed.')
@secure()
param oidcClientSecret string = ''

@description('Session signing secret (>=32 bytes) — stored in Key Vault, passed in at deploy time, never committed.')
@secure()
param sessionSecret string = ''

@description('Public base URL a customer\'s cloud trusts as our OIDC issuer (non-secret) — unit R12, ADR 0078 §1. Baked into the trust the customer created in their own console, so it is configured explicitly rather than derived from a request Host header. AWS and GCP only; the Azure leg uses a managed identity instead (ADR 0080).')
param cloudIssuerUrl string = 'https://app.vyomgrid.com'

@description('ORDERED signing-key ids for the cloud-grant issuer (non-secret). The FIRST signs; ALL are published in the JWKS — that overlap is what makes rotation safe. Each kid needs a Key Vault secret named cloud-issuer-key-<kid> and a matching app setting below.')
param cloudIssuerKids string = 'k20260903'

var planName = '${baseName}-plan'
var siteName = baseName
var kvName = replace('${baseName}-kv', '-', '')
var logAnalyticsName = '${baseName}-logs'
var appInsightsName = '${baseName}-ai'

resource logAnalytics 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logAnalyticsName
  location: location
  properties: {
    sku: {
      name: 'PerGB2018'
    }
    retentionInDays: 30
  }
}

resource appInsights 'Microsoft.Insights/components@2020-02-02' = {
  name: appInsightsName
  location: location
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logAnalytics.id
  }
}

resource keyVault 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    sku: {
      family: 'A'
      name: 'standard'
    }
    tenantId: subscription().tenantId
    enableRbacAuthorization: false
    accessPolicies: []
  }
}

resource kvSecretClientSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'oidc-client-secret'
  properties: {
    value: oidcClientSecret
  }
}

resource kvSecretSessionSecret 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: keyVault
  name: 'session-secret'
  properties: {
    value: sessionSecret
  }
}

resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  sku: {
    name: 'B1'
    tier: 'Basic'
  }
  kind: 'linux'
  properties: {
    reserved: true
  }
}

resource site 'Microsoft.Web/sites@2023-12-01' = {
  name: siteName
  location: location
  kind: 'app,linux,container'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      linuxFxVersion: containerImage
      alwaysOn: true
      // Off by default on App Service. The SPA pulls index.html, a JS bundle, a CSS
      // file and several lazy route chunks, and then holds an SSE connection open for
      // as long as the tab lives — under HTTP/1.1's 6-connections-per-host limit that
      // open stream permanently occupies one of the six. HTTP/2 multiplexes them all
      // over a single connection.
      http20Enabled: true
      appSettings: [
        {
          name: 'WEBSITES_PORT'
          value: '8000'
        }
        {
          // Custom containers default this to false, which makes /home ephemeral —
          // without it, the SQLite file at AGENT_MONITORING_DB_PATH would not survive
          // a restart or redeploy.
          name: 'WEBSITES_ENABLE_APP_SERVICE_STORAGE'
          value: 'true'
        }
        {
          name: 'AGENT_MONITORING_DB_PATH'
          value: '/home/data/agent_monitoring.db'
        }
        {
          name: 'AGENT_MONITORING_OIDC_ISSUER'
          value: oidcIssuer
        }
        {
          name: 'AGENT_MONITORING_OIDC_CLIENT_ID'
          value: oidcClientId
        }
        {
          name: 'AGENT_MONITORING_OIDC_CLIENT_SECRET'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=oidc-client-secret)'
        }
        {
          name: 'AGENT_MONITORING_SESSION_SECRET'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=session-secret)'
        }
        {
          name: 'APPLICATIONINSIGHTS_CONNECTION_STRING'
          value: appInsights.properties.ConnectionString
        }
        {
          // unit R12 (ADR 0078 §1): the OIDC issuer a customer's AWS/GCP account trusts.
          // Serves /.well-known/openid-configuration and /.well-known/jwks.json, which
          // are DELIBERATELY unauthenticated — a customer's STS fetches them anonymously
          // at every token exchange.
          name: 'AGENT_CLOUD_ISSUER_URL'
          value: cloudIssuerUrl
        }
        {
          name: 'AGENT_CLOUD_ISSUER_KIDS'
          value: cloudIssuerKids
        }
        {
          // One entry per kid in AGENT_CLOUD_ISSUER_KIDS. During a rotation there are
          // two, and BOTH must stay here until the old key's tokens have expired —
          // removing it in the same step as the switch breaks every connected customer
          // at once. See docs/architecture/07-deployment-view.md.
          name: 'AGENT_CLOUD_ISSUER_KEY_K20260903'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=cloud-issuer-key-k20260903)'
        }
        {
          // unit X1 (ADR 0127 §1): the VyomGrid-owned GitHub App. Platform secrets, not
          // per-tenant; git_credentials.py::_github_adapter resolves these env vars first.
          name: 'GITHUB_APP_ID'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=github-app-id)'
        }
        {
          name: 'GITHUB_APP_PRIVATE_KEY'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=github-app-private-key)'
        }
        {
          // unit X1 (ADR 0128): the install flow. Slug and client id are identifiers, not
          // secrets; the client secret proves installation ownership in the callback.
          name: 'GITHUB_APP_SLUG'
          value: 'vyomgrid-sdlc'
        }
        {
          name: 'GITHUB_APP_CLIENT_ID'
          value: 'Iv23liRsnSfCjGjhf3Ez'
        }
        {
          name: 'GITHUB_APP_CLIENT_SECRET'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=github-app-client-secret)'
        }
        {
          // unit R21 (ADR 0191 §2): the server-side key that encrypts the hosted worker's
          // per-org internal admission credential at rest. agent_monitoring/auth.py::
          // _internal_credential_fernet resolves this env var first.
          name: 'INTERNAL_CREDENTIAL_ENCRYPTION_KEY'
          value: '@Microsoft.KeyVault(VaultName=${kvName};SecretName=internal-credential-encryption-key)'
        }
      ]
    }
  }
}

resource kvAccessPolicy 'Microsoft.KeyVault/vaults/accessPolicies@2023-07-01' = {
  parent: keyVault
  name: 'add'
  properties: {
    accessPolicies: [
      {
        tenantId: subscription().tenantId
        objectId: site.identity.principalId
        permissions: {
          secrets: [
            'get'
            'list'
          ]
        }
      }
    ]
  }
}

output siteName string = site.name
output defaultHostName string = site.properties.defaultHostName
output principalId string = site.identity.principalId
output keyVaultName string = keyVault.name
