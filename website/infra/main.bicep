@description('Name prefix for all resources')
param resourcePrefix string = 'vyomgrid'

@description('Location for resources')
param location string = resourceGroup().location

@description('SKU for Static Web App. Standard is required for SLA and staging; Free supports custom domains too.')
@allowed(['Free', 'Standard'])
param sku string = 'Standard'

var uniqueSuffix = uniqueString(resourceGroup().id)

resource staticWebApp 'Microsoft.Web/staticSites@2022-09-01' = {
  name: '${resourcePrefix}-swa-${uniqueSuffix}'
  location: location
  tags: {
    'azd-service-name': 'web'
  }
  sku: {
    name: sku
    tier: sku
  }
  properties: {
    buildProperties: {
      appLocation: '/'
      outputLocation: ''
      skipGithubActionWorkflowGeneration: true
    }
  }
}

output AZURE_STATIC_WEB_APP_NAME string = staticWebApp.name
output SERVICE_WEB_ENDPOINT string = 'https://${staticWebApp.properties.defaultHostname}'
output SERVICE_WEB_RESOURCE_ID string = staticWebApp.id
