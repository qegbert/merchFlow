/** 统一配置与自由工具中心 API 客户端 */

import type {
  AsrHubOverview,
  ConfigExportBundle,
  ConfigImportResult,
  CustomToolCategory,
  CustomToolEvent,
  CustomToolInvokeResult,
  CustomToolItem,
  CustomToolMethod,
  CustomToolTemplateItem,
  EnvironmentDiagnostics,
  SystemToolSettings,
} from '../types/toolConfigTypes'

const API_BASE = '/api'

async function reqJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) {
        msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
      }
    } catch {
      // 保持默认错误消息
    }
    throw new Error(msg)
  }
  return (await res.json()) as T
}

export const toolConfigApi = {
  getSystemSettings: () => reqJson<SystemToolSettings>('/settings/system'),

  updateSystemSettings: (payload: Partial<SystemToolSettings>) =>
    reqJson<SystemToolSettings>('/settings/system', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  listAsrProviders: () => reqJson<AsrHubOverview>('/settings/asr/providers'),

  saveAsrProvider: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    model?: string
    language?: string
    activate?: boolean
  }) =>
    reqJson<AsrHubOverview>('/settings/asr/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  clearAsrProvider: (providerId: string) =>
    reqJson<AsrHubOverview>(`/settings/asr/config/${encodeURIComponent(providerId)}`, {
      method: 'DELETE',
    }),

  listCustomToolTemplates: () => reqJson<CustomToolTemplateItem[]>('/settings/customTools/templates'),

  listCustomTools: () => reqJson<CustomToolItem[]>('/settings/customTools'),

  createCustomTool: (payload: {
    name: string
    toolKey?: string
    category: CustomToolCategory
    description?: string
    method: CustomToolMethod
    endpointUrl: string
    headersJson?: Record<string, string>
    payloadTemplate?: string
    triggerEvents?: CustomToolEvent[]
    timeoutSec?: number
    exposeToMcp?: boolean
    enabled?: boolean
  }) =>
    reqJson<CustomToolItem>('/settings/customTools', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateCustomTool: (
    toolId: string,
    payload: Partial<{
      name: string
      category: CustomToolCategory
      description: string
      method: CustomToolMethod
      endpointUrl: string
      headersJson: Record<string, string>
      payloadTemplate: string
      triggerEvents: CustomToolEvent[]
      timeoutSec: number
      exposeToMcp: boolean
      enabled: boolean
    }>,
  ) =>
    reqJson<CustomToolItem>(`/settings/customTools/${encodeURIComponent(toolId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  deleteCustomTool: (toolId: string) =>
    reqJson<{ deleted: boolean; toolId: string }>(
      `/settings/customTools/${encodeURIComponent(toolId)}`,
      { method: 'DELETE' },
    ),

  invokeCustomTool: (
    toolId: string,
    payload: { variables?: Record<string, string | number | boolean>; dryRun?: boolean },
  ) =>
    reqJson<CustomToolInvokeResult>(`/settings/customTools/${encodeURIComponent(toolId)}/invoke`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getDiagnostics: () => reqJson<EnvironmentDiagnostics>('/settings/diagnostics'),

  exportConfig: () => reqJson<ConfigExportBundle>('/settings/export'),

  importConfig: (bundle: Record<string, unknown>, overwriteExistingTools = false) =>
    reqJson<ConfigImportResult>('/settings/import', {
      method: 'POST',
      body: JSON.stringify({ bundle, overwriteExistingTools }),
    }),
}
