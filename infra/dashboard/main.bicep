// Dashboard/API deployment: agent_monitoring served as a single-process container on
// Azure App Service, at app.vyomgrid.com. Reuses rg-vyomgrid-prod (already hosts the
// vyomgrid.com marketing site). See docs/status/... entry from the deploy session for context.

@description('Base name used to derive resource names (App Service, plan, Key Vault, App Insights).')
param baseName string = 'vyomgrid-dashboard'

@description('Region for all resources in this file — must match rg-vyomgrid-prod (centralindia).')
param location string = resourceGroup().location

@description('Public GHCR image reference, e.g. ghcr.io/mikhil1990/agent-monitoring-dashboard:latest. Deploys a placeholder Microsoft quickstart image until the first CI push publishes the real one.')
param containerImage string = 'DOCKER|mcr.microsoft.com/appsvc/staticsite:latest'

@description('OIDC issuer URL for hosted-mode auth (non-secret). Defaults to the VyomGrid Dashboard Entra ID app tenant v2.0 endpoint.')
param oidcIssuer string = 'https://login.microsoftonline.com/749804a2-0e3b-4948-9a96-f692566fc8cb/v2.0'

@description('OIDC client ID for hosted-mode auth (non-secret). Defaults to the VyomGrid Dashboard Entra ID app registration.')
param oidcClientId string = '2c093197-5041-437e-9a06-444001c6749a'

@description('OIDC client secret — stored in Key Vault, passed in at deploy time, never committed.')
@secure()
param oidcClientSecret string = ''

@description('Session signing secret (>=32 bytes) — stored in Key Vault, passed in at deploy time, never committed.')
@secure()
param sessionSecret string = ''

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
          name: 'AGENT_MONITORING_AUTH_MODE'
          value: 'hosted'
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
