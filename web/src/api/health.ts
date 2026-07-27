import apiClient from './client'

export interface HealthStatus {
  status: string
  app_name: string
  version: string
  environment: string
}

export async function getHealth(): Promise<HealthStatus> {
  const response = await apiClient.get('/api/v1/health')
  return response.data
}
