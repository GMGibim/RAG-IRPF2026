// Infraestrutura como Codigo (bonus) — provisiona os recursos do projeto:
// Storage, Azure AI Search, Azure OpenAI (com deployments de chat e embeddings),
// plano de consumo e a Function App.
//
// Deploy:
//   az group create -n rg-cogenv -l eastus2
//   az deployment group create -g rg-cogenv -f infra/main.bicep -p baseName=cogenv12dtsr

@description('Prefixo base para nomear os recursos (sem espacos, minusculo).')
param baseName string = 'cogenv12dtsr'

@description('Regiao dos recursos.')
param location string = resourceGroup().location

@description('Regiao do Azure OpenAI (nem toda regiao tem os modelos).')
param openAiLocation string = 'eastus2'

var storageName = toLower('st${baseName}')
var searchName = toLower('srch-${baseName}')
var openAiName = toLower('aoai-${baseName}')
var planName = 'plan-${baseName}'
var functionName = 'func-${baseName}'

// ---------- Storage (exigido pela Function App) ----------
resource storage 'Microsoft.Storage/storageAccounts@2023-01-01' = {
  name: storageName
  location: location
  sku: { name: 'Standard_LRS' }
  kind: 'StorageV2'
  properties: {
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
  }
}

// ---------- Azure AI Search ----------
resource search 'Microsoft.Search/searchServices@2024-06-01-preview' = {
  name: searchName
  location: location
  sku: { name: 'basic' }
  properties: {
    replicaCount: 1
    partitionCount: 1
  }
}

// ---------- Azure OpenAI ----------
resource openAi 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: openAiName
  location: openAiLocation
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: openAiName
    publicNetworkAccess: 'Enabled'
  }
}

resource chatDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openAi
  name: 'gpt-4o'
  sku: { name: 'GlobalStandard', capacity: 10 }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-4o'
      version: '2024-08-06'
    }
  }
}

resource embeddingDeployment 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: openAi
  name: 'text-embedding-3-small'
  // Deployments do mesmo recurso precisam ser criados em serie.
  dependsOn: [ chatDeployment ]
  sku: { name: 'Standard', capacity: 10 }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

// ---------- Plano de consumo + Function App ----------
resource plan 'Microsoft.Web/serverfarms@2023-12-01' = {
  name: planName
  location: location
  sku: { name: 'Y1', tier: 'Dynamic' }
  properties: { reserved: true } // Linux
}

resource functionApp 'Microsoft.Web/sites@2023-12-01' = {
  name: functionName
  location: location
  kind: 'functionapp,linux'
  properties: {
    serverFarmId: plan.id
    siteConfig: {
      linuxFxVersion: 'Python|3.11'
      appSettings: [
        { name: 'FUNCTIONS_EXTENSION_VERSION', value: '~4' }
        { name: 'FUNCTIONS_WORKER_RUNTIME', value: 'python' }
        { name: 'AzureWebJobsFeatureFlags', value: 'EnableWorkerIndexing' }
        {
          name: 'AzureWebJobsStorage'
          value: 'DefaultEndpointsProtocol=https;AccountName=${storage.name};AccountKey=${storage.listKeys().keys[0].value};EndpointSuffix=core.windows.net'
        }
        { name: 'AZURE_OPENAI_ENDPOINT', value: '${openAi.properties.endpoint}openai/v1' }
        { name: 'AZURE_OPENAI_KEY', value: openAi.listKeys().key1 }
        { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT', value: 'gpt-4o' }
        { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: 'text-embedding-3-small' }
        { name: 'AZURE_SEARCH_ENDPOINT', value: 'https://${search.name}.search.windows.net' }
        { name: 'AZURE_SEARCH_KEY', value: search.listAdminKeys().primaryKey }
        { name: 'AZURE_SEARCH_INDEX_NAME', value: 'documents-index' }
      ]
    }
  }
}

output functionAppName string = functionApp.name
output searchEndpoint string = 'https://${search.name}.search.windows.net'
output openAiEndpoint string = openAi.properties.endpoint
