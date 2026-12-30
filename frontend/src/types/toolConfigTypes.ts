/** 统一配置与自由工具中心 TypeScript 类型定义 */

export interface FeatureFlags {
  enableDiscovery: boolean
  enableCharacterSwap: boolean
  enableHarnessLab: boolean
  enableOfflineOnlyMode: boolean
}

export interface SystemToolSettings {
  ffmpegBin: string
  ffprobeBin: string
  whisperBin: string
  defaultResolution: '540p' | '1080p'
  defaultFps: number
  maxRenderConcurrency: number
  defaultExportDir: string
  enableAutoRepair: boolean
  defaultPassScore: number
  maxRepairRounds: number
  enableVlmVisualCheck: boolean
  defaultBudgetCapCny: number
  minExperimentImpressions: number
  featureFlags: FeatureFlags
  updatedAt?: string | null
}

export interface AsrProviderStatusItem {
  providerId: string
  displayName: string
  region: string
  requiresApiKey: boolean
  defaultBaseUrl: string
  defaultModel: string
  models: Array<{ id: string; name: string }>
  keyPlaceholder: string
  docHint: string
  hasApiKey: boolean
  maskedApiKey: string
  configuredBaseUrl: string
  configuredModel: string
  language: string
  isActive: boolean
}

export interface AsrHubOverview {
  activeProviderId: string
  activeDisplayName: string
  activeModel: string
  ready: boolean
  localWhisperAvailable: boolean
  providers: AsrProviderStatusItem[]
}

export type CustomToolCategory = 'webhook' | 'notify' | 'httpApi' | 'workflow'
export type CustomToolMethod = 'GET' | 'POST' | 'PUT'
export type CustomToolEvent = 'manual' | 'onVariantApproved' | 'onScheduleExported' | 'onWinnerDetected'

export interface CustomToolItem {
  id: string
  toolKey: string
  name: string
  category: CustomToolCategory
  description: string
  method: CustomToolMethod
  endpointUrl: string
  maskedHeaders: Record<string, string>
  headerKeys: string[]
  payloadTemplate: string
  triggerEvents: CustomToolEvent[]
  timeoutSec: number
  exposeToMcp: boolean
  enabled: boolean
  lastTestStatus: 'untested' | 'ok' | 'failed' | string
  lastTestMessage: string
  lastTestedAt?: string | null
  createdAt?: string | null
}

export interface CustomToolTemplateItem {
  templateId: string
  name: string
  category: CustomToolCategory
  description: string
  method: CustomToolMethod
  endpointPlaceholder: string
  headersTemplate: Record<string, string>
  payloadTemplate: string
  triggerEvents: CustomToolEvent[]
}

export interface CustomToolInvokeResult {
  ok: boolean
  toolId: string
  toolKey: string
  toolName: string
  dryRun: boolean
  httpStatus?: number | null
  latencyMs: number
  renderedPayload: string
  responsePreview: string
  message: string
}

export interface DiagnosticCheckItem {
  checkId: string
  name: string
  status: 'ok' | 'warn' | 'error'
  detail: string
  fixHint: string
}

export interface ToolStackStatusItem {
  toolType: string
  label: string
  activeEngine: string
  ready: boolean
  modeHint: string
}

export interface EnvironmentDiagnostics {
  overallStatus: 'healthy' | 'degraded' | 'actionRequired'
  offlineOnlyMode: boolean
  checkedAt: string
  checks: DiagnosticCheckItem[]
  toolStack: ToolStackStatusItem[]
  diskFreeGb: number
  customToolsEnabledCount: number
}

export interface ConfigExportBundle {
  schemaVersion: string
  exportedAt: string
  securityNotice: string
  systemSettings: SystemToolSettings
  activeProviders: Record<string, Record<string, unknown>>
  customTools: Array<Record<string, unknown>>
}

export interface ConfigImportResult {
  ok: boolean
  updatedSystemSettings: boolean
  importedCustomTools: number
  skippedCustomTools: number
  notes: string[]
}
