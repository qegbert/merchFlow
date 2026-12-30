/** 统一「配置与工具中心」一级页面（环境诊断 · 内置 6 大 AI/媒体工具 · 自由自定义外部工具 · 运行参数与模块开关） */

import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Download,
  ExternalLink,
  Film,
  Mic,
  Play,
  Plus,
  Power,
  RefreshCw,
  Save,
  Search,
  Shield,
  Sliders,
  Trash2,
  Upload,
  UserRoundCheck,
  Volume2,
  Webhook,
  Wrench,
  XCircle,
} from 'lucide-react'
import type { LlmProvidersOverview } from '../types/merchFlowTypes'
import type {
  AsrHubOverview,
  CustomToolCategory,
  CustomToolEvent,
  CustomToolInvokeResult,
  CustomToolItem,
  CustomToolMethod,
  CustomToolTemplateItem,
  EnvironmentDiagnostics,
  SystemToolSettings,
} from '../types/toolConfigTypes'
import type {
  CharacterSwapOverview,
  SearchProvidersOverview,
  TtsHubOverview,
  VideoHubOverview,
} from '../types/v2Types'

type SettingsTabId = 'overview' | 'builtinTools' | 'customTools' | 'runtime'

interface SettingsToolsViewProps {
  systemSettings: SystemToolSettings | undefined
  diagnostics: EnvironmentDiagnostics | undefined
  asrOverview: AsrHubOverview | undefined
  llmOverview: LlmProvidersOverview | undefined
  ttsOverview: TtsHubOverview | undefined
  videoOverview: VideoHubOverview | undefined
  swapOverview: CharacterSwapOverview | undefined
  searchOverview: SearchProvidersOverview | undefined
  customTools: CustomToolItem[]
  customTemplates: CustomToolTemplateItem[]
  savingSystem: boolean
  savingAsr: boolean
  savingSwap: boolean
  savingSearch: boolean
  savingCustomTool: boolean
  invokingToolId: string | null
  lastInvokeResult: CustomToolInvokeResult | null
  onRefreshDiagnostics: () => void
  onOpenAiHub: (tab: 'llm' | 'tts' | 'video') => void
  onSaveSystemSettings: (payload: Partial<SystemToolSettings>) => void
  onSaveAsrProvider: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    model?: string
    language?: string
    activate?: boolean
  }) => void
  onClearAsrProvider: (providerId: string) => void
  onSaveSwapConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    model?: string
    activate?: boolean
  }) => void
  onSaveSearchConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    activate?: boolean
  }) => void
  onClearSearchConfig: (providerId: string) => void
  onCreateCustomTool: (payload: {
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
  }) => void
  onUpdateCustomTool: (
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
  ) => void
  onDeleteCustomTool: (toolId: string) => void
  onInvokeCustomTool: (toolId: string, dryRun: boolean) => void
  onExportConfig: () => Promise<void>
  onImportConfig: (bundle: Record<string, unknown>, overwriteExistingTools: boolean) => Promise<void>
}

const EVENT_LABELS: Record<CustomToolEvent, string> = {
  manual: '手动触发 / 测试',
  onVariantApproved: '审片过审自动触发',
  onScheduleExported: '排期导出自动触发',
  onWinnerDetected: '高转化爆款触发',
}

const CATEGORY_LABELS: Record<CustomToolCategory, string> = {
  notify: '群机器人通知',
  webhook: '通用 Webhook',
  workflow: 'n8n / 自动化流',
  httpApi: '外部 HTTP API',
}

export function SettingsToolsView({
  systemSettings,
  diagnostics,
  asrOverview,
  llmOverview,
  ttsOverview,
  videoOverview,
  swapOverview,
  searchOverview,
  customTools,
  customTemplates,
  savingSystem,
  savingAsr,
  savingSwap,
  savingSearch,
  savingCustomTool,
  invokingToolId,
  lastInvokeResult,
  onRefreshDiagnostics,
  onOpenAiHub,
  onSaveSystemSettings,
  onSaveAsrProvider,
  onClearAsrProvider,
  onSaveSwapConfig,
  onSaveSearchConfig,
  onClearSearchConfig,
  onCreateCustomTool,
  onUpdateCustomTool,
  onDeleteCustomTool,
  onInvokeCustomTool,
  onExportConfig,
  onImportConfig,
}: SettingsToolsViewProps) {
  const [activeTab, setActiveTab] = useState<SettingsTabId>('overview')
  const importFileRef = useRef<HTMLInputElement>(null)

  // 运行参数表单草稿
  const [sysDraft, setSysDraft] = useState<SystemToolSettings | null>(null)
  useEffect(() => {
    if (systemSettings) {
      setSysDraft(systemSettings)
    }
  }, [systemSettings])

  // 独立 ASR 配置状态
  const [selectedAsrId, setSelectedAsrId] = useState('autoReuse')
  const [asrApiKey, setAsrApiKey] = useState('')
  const [asrApiBase, setAsrApiBase] = useState('')
  const [asrModel, setAsrModel] = useState('')
  const [asrLang, setAsrLang] = useState('zh')

  useEffect(() => {
    if (!asrOverview) return
    const current =
      asrOverview.providers.find((p) => p.providerId === selectedAsrId) ??
      asrOverview.providers.find((p) => p.isActive) ??
      asrOverview.providers[0]
    if (current) {
      if (selectedAsrId === 'autoReuse' && asrOverview.activeProviderId !== 'autoReuse') {
        setSelectedAsrId(asrOverview.activeProviderId)
      }
      setAsrApiBase(current.configuredBaseUrl || current.defaultBaseUrl)
      setAsrModel(current.configuredModel || current.defaultModel)
      setAsrLang(current.language || 'zh')
    }
  }, [asrOverview, selectedAsrId])

  // 视频换人配置状态
  const [selectedSwapId, setSelectedSwapId] = useState('localAvatarAnchor')
  const [swapApiKey, setSwapApiKey] = useState('')
  const [swapApiBase, setSwapApiBase] = useState('')
  const [swapModel, setSwapModel] = useState('')

  useEffect(() => {
    if (!swapOverview) return
    const current =
      swapOverview.providers.find((p) => p.providerId === selectedSwapId) ?? swapOverview.providers[0]
    if (current) {
      setSwapApiBase(current.configuredBaseUrl || current.defaultBaseUrl)
      setSwapModel(current.configuredModel || current.defaultModel)
    }
  }, [swapOverview, selectedSwapId])

  // 联网搜索配置状态
  const [selectedSearchId, setSelectedSearchId] = useState('bocha')
  const [searchApiKey, setSearchApiKey] = useState('')
  const [searchApiBase, setSearchApiBase] = useState('')

  useEffect(() => {
    if (!searchOverview) return
    const current =
      searchOverview.providers.find((p) => p.providerId === selectedSearchId) ??
      searchOverview.providers[0]
    if (current) {
      setSearchApiBase(current.configuredBaseUrl || current.defaultBaseUrl)
    }
  }, [searchOverview, selectedSearchId])

  // 自由自定义工具编辑器状态
  const [editingToolId, setEditingToolId] = useState<string | null>(null)
  const [toolName, setToolName] = useState('')
  const [toolKey, setToolKey] = useState('')
  const [toolCategory, setToolCategory] = useState<CustomToolCategory>('notify')
  const [toolDesc, setToolDesc] = useState('')
  const [toolMethod, setToolMethod] = useState<CustomToolMethod>('POST')
  const [toolEndpoint, setToolEndpoint] = useState('')
  const [toolHeadersText, setToolHeadersText] = useState('{\n  "Content-Type": "application/json"\n}')
  const [toolPayload, setToolPayload] = useState(
    '{\n  "event": "{{event}}",\n  "trackingCode": "{{trackingCode}}",\n  "title": "{{title}}"\n}',
  )
  const [toolEvents, setToolEvents] = useState<CustomToolEvent[]>(['manual'])
  const [toolTimeout, setToolTimeout] = useState(12)
  const [toolExposeMcp, setToolExposeMcp] = useState(true)
  const [toolEnabled, setToolEnabled] = useState(true)
  const [toolFormError, setToolFormError] = useState<string | null>(null)

  const resetCustomToolForm = () => {
    setEditingToolId(null)
    setToolName('')
    setToolKey('')
    setToolCategory('notify')
    setToolDesc('')
    setToolMethod('POST')
    setToolEndpoint('')
    setToolHeadersText('{\n  "Content-Type": "application/json"\n}')
    setToolPayload(
      '{\n  "event": "{{event}}",\n  "trackingCode": "{{trackingCode}}",\n  "title": "{{title}}"\n}',
    )
    setToolEvents(['manual'])
    setToolTimeout(12)
    setToolExposeMcp(true)
    setToolEnabled(true)
    setToolFormError(null)
  }

  const applyTemplate = (tpl: CustomToolTemplateItem) => {
    setEditingToolId(null)
    setToolName(tpl.name)
    setToolKey('')
    setToolCategory(tpl.category)
    setToolDesc(tpl.description)
    setToolMethod(tpl.method)
    setToolEndpoint(tpl.endpointPlaceholder)
    setToolHeadersText(JSON.stringify(tpl.headersTemplate, null, 2))
    setToolPayload(tpl.payloadTemplate)
    setToolEvents(tpl.triggerEvents)
    setToolTimeout(12)
    setToolExposeMcp(true)
    setToolEnabled(true)
    setToolFormError(null)
  }

  const startEditTool = (item: CustomToolItem) => {
    setEditingToolId(item.id)
    setToolName(item.name)
    setToolKey(item.toolKey)
    setToolCategory(item.category)
    setToolDesc(item.description)
    setToolMethod(item.method)
    setToolEndpoint(item.endpointUrl)
    setToolHeadersText(JSON.stringify(item.maskedHeaders || {}, null, 2))
    setToolPayload(item.payloadTemplate)
    setToolEvents(item.triggerEvents)
    setToolTimeout(item.timeoutSec)
    setToolExposeMcp(item.exposeToMcp)
    setToolEnabled(item.enabled)
    setToolFormError(null)
  }

  const toggleToolEvent = (ev: CustomToolEvent) => {
    setToolEvents((prev) =>
      prev.includes(ev) ? (prev.length > 1 ? prev.filter((x) => x !== ev) : prev) : [...prev, ev],
    )
  }

  const handleSubmitCustomTool = (e: React.FormEvent) => {
    e.preventDefault()
    setToolFormError(null)
    let parsedHeaders: Record<string, string> = {}
    if (toolHeadersText.trim()) {
      try {
        const obj = JSON.parse(toolHeadersText)
        if (typeof obj !== 'object' || Array.isArray(obj) || obj === null) {
          setToolFormError('请求头 Headers 必须是 JSON 对象（例如 {"Authorization": "Bearer xxx"}）')
          return
        }
        parsedHeaders = obj as Record<string, string>
      } catch {
        setToolFormError('请求头 Headers JSON 格式不合法，请检查引号与逗号')
        return
      }
    }

    if (editingToolId) {
      onUpdateCustomTool(editingToolId, {
        name: toolName.trim(),
        category: toolCategory,
        description: toolDesc.trim(),
        method: toolMethod,
        endpointUrl: toolEndpoint.trim(),
        headersJson: parsedHeaders,
        payloadTemplate: toolPayload,
        triggerEvents: toolEvents,
        timeoutSec: toolTimeout,
        exposeToMcp: toolExposeMcp,
        enabled: toolEnabled,
      })
      resetCustomToolForm()
    } else {
      onCreateCustomTool({
        name: toolName.trim(),
        toolKey: toolKey.trim() || undefined,
        category: toolCategory,
        description: toolDesc.trim(),
        method: toolMethod,
        endpointUrl: toolEndpoint.trim(),
        headersJson: parsedHeaders,
        payloadTemplate: toolPayload,
        triggerEvents: toolEvents,
        timeoutSec: toolTimeout,
        exposeToMcp: toolExposeMcp,
        enabled: toolEnabled,
      })
      resetCustomToolForm()
    }
  }

  const activeAsrPreset = asrOverview?.providers.find((p) => p.providerId === selectedAsrId)
  const activeSwapPreset = swapOverview?.providers.find((p) => p.providerId === selectedSwapId)
  const activeSearchPreset = searchOverview?.providers.find((p) => p.providerId === selectedSearchId)

  return (
    <div className="space-y-5">
      {/* 顶部分段切换栏 */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#e4e4de] bg-white px-4 py-3">
        <div className="flex flex-wrap gap-1.5">
          {(
            [
              ['overview', '环境诊断与工具总览', Activity],
              ['builtinTools', 'AI 与音视频工具', Cpu],
              ['customTools', `自定义工具 (${customTools.length})`, Webhook],
              ['runtime', '运行参数与模块开关', Sliders],
            ] as const
          ).map(([id, label, Icon]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                activeTab === id
                  ? 'bg-[#141413] text-white'
                  : 'text-[#62625d] hover:bg-[#f5f5f2] hover:text-[#141413]'
              }`}
            >
              <Icon className={`h-3.5 w-3.5 ${activeTab === id ? 'text-[#fb923c]' : ''}`} />
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={importFileRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (!f) return
              void f.text().then(async (txt) => {
                try {
                  const parsed = JSON.parse(txt) as Record<string, unknown>
                  await onImportConfig(parsed, false)
                } catch {
                  // 忽略解析异常
                }
              })
              e.target.value = ''
            }}
          />
          <button
            type="button"
            onClick={() => void onExportConfig()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
          >
            <Download className="h-3.5 w-3.5 text-[#ea580c]" />
            导出脱敏配置
          </button>
          <button
            type="button"
            onClick={() => importFileRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
          >
            <Upload className="h-3.5 w-3.5 text-[#62625d]" />
            导入配置 JSON
          </button>
        </div>
      </div>

      {/* ================= Tab 1：环境诊断与 7 大工具总览 ================= */}
      {activeTab === 'overview' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <section className="rounded-2xl border border-[#e4e4de] bg-white p-5 lg:col-span-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#141413]">本机运行环境一键健康诊断</h2>
                <p className="text-xs text-[#62625d]">
                  实时核验 FFmpeg、ffprobe、中文字体、本机 Whisper 与磁盘余量
                </p>
              </div>
              <button
                type="button"
                onClick={onRefreshDiagnostics}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
              >
                <RefreshCw className="h-3.5 w-3.5 text-[#ea580c]" />
                重新检测
              </button>
            </div>

            <div className="space-y-2.5">
              {(diagnostics?.checks ?? []).map((item) => (
                <div
                  key={item.checkId}
                  className="rounded-xl border border-[#e4e4de] bg-[#fafaf8] p-3 text-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 font-semibold text-[#141413]">
                      {item.status === 'ok' ? (
                        <CheckCircle2 className="h-4 w-4 text-[#15803d]" />
                      ) : item.status === 'warn' ? (
                        <AlertTriangle className="h-4 w-4 text-[#d97706]" />
                      ) : (
                        <XCircle className="h-4 w-4 text-[#dc2626]" />
                      )}
                      {item.name}
                    </div>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                        item.status === 'ok'
                          ? 'bg-[#dcfce7] text-[#15803d]'
                          : item.status === 'warn'
                            ? 'bg-[#fef3c7] text-[#92400e]'
                            : 'bg-[#fee2e2] text-[#b91c1c]'
                      }`}
                    >
                      {item.status === 'ok' ? '正常' : item.status === 'warn' ? '可选告警' : '需修复'}
                    </span>
                  </div>
                  <p className="mt-1 break-all font-mono text-[11px] text-[#62625d]">{item.detail}</p>
                  {item.fixHint && (
                    <p className="mt-1 text-[11px] text-[#9a3412]">修复建议：{item.fixHint}</p>
                  )}
                </div>
              ))}
            </div>
          </section>

          <section className="rounded-2xl border border-[#e4e4de] bg-white p-5 lg:col-span-6">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#141413]">已接入工具链全景状态（7 大类）</h2>
                <p className="text-xs text-[#62625d]">所有工具自由插拔，未配云端 Key 也能离线跑通主流程</p>
              </div>
              {diagnostics?.offlineOnlyMode && (
                <span className="rounded-full bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-[#fb923c]">
                  纯离线隐私模式生效中
                </span>
              )}
            </div>

            <div className="space-y-2.5">
              {(diagnostics?.toolStack ?? []).map((t) => (
                <div
                  key={t.toolType}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-3 text-xs"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span
                        className={`h-2 w-2 shrink-0 rounded-full ${
                          t.ready ? 'bg-[#15803d]' : 'bg-[#d4d4d8]'
                        }`}
                      />
                      <span className="font-semibold text-[#141413]">{t.label}</span>
                    </div>
                    <div className="mt-0.5 truncate font-mono text-[11px] text-[#ea580c]">
                      {t.activeEngine}
                    </div>
                    <div className="mt-0.5 text-[11px] text-[#62625d]">{t.modeHint}</div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      if (t.toolType === 'llm' || t.toolType === 'tts' || t.toolType === 'video') {
                        onOpenAiHub(t.toolType)
                      } else if (t.toolType === 'customTools') {
                        setActiveTab('customTools')
                      } else {
                        setActiveTab('builtinTools')
                      }
                    }}
                    className="shrink-0 rounded-lg border border-[#e4e4de] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#141413] hover:border-[#ea580c] hover:text-[#ea580c]"
                  >
                    配置 →
                  </button>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {/* ================= Tab 2：内置 AI 与音视频工具统一配置 ================= */}
      {activeTab === 'builtinTools' && (
        <div className="space-y-5">
          {/* 顶部三联卡片：直达 AI Hub（LLM / TTS / Video） */}
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold text-[#141413]">
                  <Cpu className="h-4 w-4 text-[#ea580c]" />
                  文本大模型（10 厂商）
                </div>
                <button
                  type="button"
                  onClick={() => onOpenAiHub('llm')}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#2d2d2b]"
                >
                  管理 Key
                  <ExternalLink className="h-3 w-3" />
                </button>
              </div>
              <p className="mt-2 truncate font-mono text-xs text-[#ea580c]">
                {llmOverview?.usingExternalLlm
                  ? `${llmOverview.activeDisplayName} · ${llmOverview.activeModel}`
                  : '内置本地规则基线（免 Key）'}
              </p>
              <p className="mt-1 text-[11px] text-[#62625d]">用于爆款脚本拆解、账号人设改写与自愈润色</p>
            </div>

            <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold text-[#141413]">
                  <Volume2 className="h-4 w-4 text-[#ea580c]" />
                  语音合成 TTS（6 厂商）
                </div>
                <button
                  type="button"
                  onClick={() => onOpenAiHub('tts')}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#2d2d2b]"
                >
                  管理与试听
                  <ExternalLink className="h-3 w-3" />
                </button>
              </div>
              <p className="mt-2 truncate font-mono text-xs text-[#15803d]">
                {ttsOverview ? `${ttsOverview.activeDisplayName} · ${ttsOverview.activeVoice}` : '默认 Edge-TTS'}
              </p>
              <p className="mt-1 text-[11px] text-[#62625d]">
                支持小米 MiMo / OpenAI / 硅基流动 / MiniMax / Edge / 本地 GPT-SoVITS
              </p>
            </div>

            <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-bold text-[#141413]">
                  <Film className="h-4 w-4 text-[#ea580c]" />
                  视频生成大模型（7 厂商）
                </div>
                <button
                  type="button"
                  onClick={() => onOpenAiHub('video')}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#2d2d2b]"
                >
                  管理 Key
                  <ExternalLink className="h-3 w-3" />
                </button>
              </div>
              <p className="mt-2 truncate font-mono text-xs text-[#141413]">
                {videoOverview?.usingVideoModel
                  ? `${videoOverview.activeDisplayName} · ${videoOverview.activeModel}`
                  : '未配置（可直接实拍分桶混剪）'}
              </p>
              <p className="mt-1 text-[11px] text-[#62625d]">
                豆包 Seedance / 阿里万相 / 智谱 / MiniMax / 可灵 / ComfyUI
              </p>
            </div>
          </div>

          {/* 独立 ASR 语音转写配置 */}
          <section className="rounded-2xl border border-[#e4e4de] bg-white p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Mic className="h-4 w-4 text-[#ea580c]" />
                <h3 className="text-sm font-bold text-[#141413]">独立 ASR 语音转写工具（参考视频自动拆词）</h3>
              </div>
              <span className="rounded-full bg-[#fafaf8] px-2.5 py-0.5 font-mono text-[11px] text-[#62625d] border border-[#e4e4de]">
                当前激活：{asrOverview?.activeDisplayName ?? '自动复用'}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
              <div className="space-y-1.5 md:col-span-5">
                {(asrOverview?.providers ?? []).map((p) => (
                  <button
                    key={p.providerId}
                    type="button"
                    onClick={() => {
                      setSelectedAsrId(p.providerId)
                      setAsrApiKey('')
                    }}
                    className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left text-xs transition ${
                      selectedAsrId === p.providerId
                        ? 'border-[#ea580c] bg-[#fffaf5]'
                        : 'border-[#e4e4de] bg-[#fafaf8] hover:bg-white'
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="truncate font-semibold text-[#141413]">{p.displayName}</div>
                      <div className="text-[10px] text-[#62625d]">
                        {p.region} · {p.hasApiKey ? `已配 Key (${p.maskedApiKey})` : p.requiresApiKey ? '未配 Key' : '免 Key'}
                      </div>
                    </div>
                    {p.isActive && (
                      <span className="shrink-0 rounded-full bg-[#dcfce7] px-2 py-0.5 text-[10px] font-semibold text-[#15803d]">
                        已启用
                      </span>
                    )}
                  </button>
                ))}
              </div>

              <div className="space-y-3 rounded-xl border border-[#e4e4de] bg-[#fafaf8] p-4 text-xs md:col-span-7">
                {activeAsrPreset && (
                  <>
                    <div className="font-semibold text-[#141413]">{activeAsrPreset.displayName}</div>
                    <p className="text-[11px] text-[#62625d]">{activeAsrPreset.docHint}</p>
                    <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                      {activeAsrPreset.providerId !== 'autoReuse' &&
                        activeAsrPreset.providerId !== 'localWhisperCli' && (
                          <label className="block sm:col-span-2">
                            <span className="mb-1 block text-[11px] font-medium text-[#62625d]">
                              API Key {activeAsrPreset.hasApiKey ? `（已保存 ${activeAsrPreset.maskedApiKey}，留空保留原 Key）` : ''}
                            </span>
                            <input
                              type="password"
                              value={asrApiKey}
                              onChange={(e) => setAsrApiKey(e.target.value)}
                              placeholder={activeAsrPreset.keyPlaceholder}
                              className="merchFieldInput bg-white text-xs"
                            />
                          </label>
                        )}
                      {activeAsrPreset.providerId !== 'autoReuse' &&
                        activeAsrPreset.providerId !== 'localWhisperCli' && (
                          <label className="block sm:col-span-2">
                            <span className="mb-1 block text-[11px] font-medium text-[#62625d]">接口地址 (Endpoint)</span>
                            <input
                              type="text"
                              value={asrApiBase}
                              onChange={(e) => setAsrApiBase(e.target.value)}
                              className="merchFieldInput bg-white font-mono text-xs"
                            />
                          </label>
                        )}
                      <label className="block">
                        <span className="mb-1 block text-[11px] font-medium text-[#62625d]">模型名称</span>
                        <input
                          type="text"
                          value={asrModel}
                          onChange={(e) => setAsrModel(e.target.value)}
                          className="merchFieldInput bg-white font-mono text-xs"
                        />
                      </label>
                      <label className="block">
                        <span className="mb-1 block text-[11px] font-medium text-[#62625d]">转写语种</span>
                        <select
                          value={asrLang}
                          onChange={(e) => setAsrLang(e.target.value)}
                          className="merchFieldInput bg-white text-xs"
                        >
                          <option value="zh">中文 (zh)</option>
                          <option value="en">英文 (en)</option>
                          <option value="auto">自动识别 (auto)</option>
                        </select>
                      </label>
                    </div>
                    <div className="flex flex-wrap items-center justify-end gap-2">
                      {activeAsrPreset.hasApiKey && (
                        <button
                          type="button"
                          onClick={() => onClearAsrProvider(activeAsrPreset.providerId)}
                          className="rounded-lg border border-[#fecaca] bg-white px-3 py-1.5 text-xs font-medium text-[#b91c1c] hover:bg-[#fef2f2]"
                        >
                          清除密钥
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={savingAsr}
                        onClick={() => {
                          onSaveAsrProvider({
                            providerId: activeAsrPreset.providerId,
                            apiKey: asrApiKey.trim(),
                            apiBase: asrApiBase.trim(),
                            model: asrModel.trim(),
                            language: asrLang,
                            activate: true,
                          })
                          setAsrApiKey('')
                        }}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-[#ea580c] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                      >
                        <Save className="h-3.5 w-3.5" />
                        {savingAsr ? '保存中...' : '保存并启用该 ASR 工具'}
                      </button>
                    </div>
                  </>
                )}
              </div>
            </div>
          </section>

          {/* 视频换人 + 联网搜索 双栏统一配置 */}
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* 视频换人引擎 */}
            <section className="rounded-2xl border border-[#e4e4de] bg-white p-5 text-xs">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 font-bold text-[#141413]">
                  <UserRoundCheck className="h-4 w-4 text-[#ea580c]" />
                  视频换人 / 主播复刻引擎
                </div>
                <span className="font-mono text-[11px] text-[#15803d]">
                  {swapOverview?.activeDisplayName ?? '本地主播复刻'}
                </span>
              </div>
              <div className="space-y-2.5">
                <select
                  value={selectedSwapId}
                  onChange={(e) => {
                    setSelectedSwapId(e.target.value)
                    setSwapApiKey('')
                  }}
                  className="merchFieldInput text-xs"
                >
                  {(swapOverview?.providers ?? []).map((p) => (
                    <option key={p.providerId} value={p.providerId}>
                      {p.displayName} {p.isActive ? '（当前启用）' : ''}
                    </option>
                  ))}
                </select>
                {activeSwapPreset && (
                  <>
                    <p className="text-[11px] text-[#62625d]">{activeSwapPreset.docHint}</p>
                    {activeSwapPreset.requiresApiKey && (
                      <input
                        type="password"
                        value={swapApiKey}
                        onChange={(e) => setSwapApiKey(e.target.value)}
                        placeholder={
                          activeSwapPreset.hasApiKey
                            ? `已保存 ${activeSwapPreset.maskedApiKey}（留空保持不变）`
                            : activeSwapPreset.keyPlaceholder
                        }
                        className="merchFieldInput text-xs"
                      />
                    )}
                    <div className="grid grid-cols-2 gap-2">
                      <input
                        type="text"
                        value={swapApiBase}
                        onChange={(e) => setSwapApiBase(e.target.value)}
                        placeholder="API / ComfyUI 地址"
                        className="merchFieldInput font-mono text-xs"
                      />
                      <input
                        type="text"
                        value={swapModel}
                        onChange={(e) => setSwapModel(e.target.value)}
                        placeholder="模型名"
                        className="merchFieldInput font-mono text-xs"
                      />
                    </div>
                    <div className="flex justify-end">
                      <button
                        type="button"
                        disabled={savingSwap}
                        onClick={() => {
                          onSaveSwapConfig({
                            providerId: activeSwapPreset.providerId,
                            apiKey: swapApiKey.trim(),
                            apiBase: swapApiBase.trim(),
                            model: swapModel.trim(),
                            activate: true,
                          })
                          setSwapApiKey('')
                        }}
                        className="rounded-lg bg-[#141413] px-4 py-1.5 font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                      >
                        {savingSwap ? '保存中...' : '保存并启用换人引擎'}
                      </button>
                    </div>
                  </>
                )}
              </div>
            </section>

            {/* AI 联网搜索引擎 */}
            <section className="rounded-2xl border border-[#e4e4de] bg-white p-5 text-xs">
              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 font-bold text-[#141413]">
                  <Search className="h-4 w-4 text-[#ea580c]" />
                  AI 联网爆品搜索引擎
                </div>
                <span className="font-mono text-[11px] text-[#62625d]">
                  {searchOverview?.activeDisplayName ?? '未配 Key（支持语料离线统计）'}
                </span>
              </div>
              <div className="space-y-2.5">
                <select
                  value={selectedSearchId}
                  onChange={(e) => {
                    setSelectedSearchId(e.target.value)
                    setSearchApiKey('')
                  }}
                  className="merchFieldInput text-xs"
                >
                  {(searchOverview?.providers ?? []).map((p) => (
                    <option key={p.providerId} value={p.providerId}>
                      {p.displayName} {p.isActive ? '（当前启用）' : ''}
                    </option>
                  ))}
                </select>
                {activeSearchPreset && (
                  <>
                    <p className="text-[11px] text-[#62625d]">{activeSearchPreset.docHint}</p>
                    <input
                      type="password"
                      value={searchApiKey}
                      onChange={(e) => setSearchApiKey(e.target.value)}
                      placeholder={
                        activeSearchPreset.hasApiKey
                          ? `已保存 ${activeSearchPreset.maskedApiKey}（留空保持不变）`
                          : activeSearchPreset.keyPlaceholder
                      }
                      className="merchFieldInput text-xs"
                    />
                    <input
                      type="text"
                      value={searchApiBase}
                      onChange={(e) => setSearchApiBase(e.target.value)}
                      placeholder="搜索端点地址"
                      className="merchFieldInput font-mono text-xs"
                    />
                    <div className="flex justify-end gap-2">
                      {activeSearchPreset.hasApiKey && (
                        <button
                          type="button"
                          onClick={() => onClearSearchConfig(activeSearchPreset.providerId)}
                          className="rounded-lg border border-[#fecaca] bg-white px-3 py-1.5 font-medium text-[#b91c1c]"
                        >
                          清除 Key
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={savingSearch}
                        onClick={() => {
                          onSaveSearchConfig({
                            providerId: activeSearchPreset.providerId,
                            apiKey: searchApiKey.trim(),
                            apiBase: searchApiBase.trim(),
                            activate: true,
                          })
                          setSearchApiKey('')
                        }}
                        className="rounded-lg bg-[#141413] px-4 py-1.5 font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                      >
                        {savingSearch ? '保存中...' : '保存并启用搜索引擎'}
                      </button>
                    </div>
                  </>
                )}
              </div>
            </section>
          </div>
        </div>
      )}

      {/* ================= Tab 3：用户自由配置的自定义外部工具 ================= */}
      {activeTab === 'customTools' && (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* 左侧：自由创建/编辑工具表单 + 5 套开箱模板 */}
          <section className="space-y-4 rounded-2xl border border-[#e4e4de] bg-white p-5 lg:col-span-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#141413]">
                  {editingToolId ? '编辑自定义工具' : '自由添加外部工具 / Webhook'}
                </h2>
                <p className="text-xs text-[#62625d]">
                  自由对接飞书/钉钉/企业微信/n8n/自建选品或剪辑 API，可选自动事件触发或暴露给 MCP Agent
                </p>
              </div>
              {editingToolId && (
                <button
                  type="button"
                  onClick={resetCustomToolForm}
                  className="text-xs font-semibold text-[#ea580c] hover:underline"
                >
                  取消编辑
                </button>
              )}
            </div>

            {/* 5 套开箱模板快捷填充 */}
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold text-[#62625d]">一键套用开箱模板：</div>
              <div className="flex flex-wrap gap-1.5">
                {customTemplates.map((tpl) => (
                  <button
                    key={tpl.templateId}
                    type="button"
                    onClick={() => applyTemplate(tpl)}
                    className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-2.5 py-1 text-[11px] font-medium text-[#141413] hover:border-[#ea580c] hover:bg-[#fffaf5] hover:text-[#c2410c]"
                  >
                    + {tpl.name.split('（')[0]}
                  </button>
                ))}
              </div>
            </div>

            <form onSubmit={handleSubmitCustomTool} className="space-y-3 text-xs">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">工具名称 *</span>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={toolName}
                    onChange={(e) => setToolName(e.target.value)}
                    placeholder="如：飞书带货运营群播报"
                    className="merchFieldInput text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">工具标识 toolKey（可选，MCP 调用名）</span>
                  <input
                    type="text"
                    value={toolKey}
                    disabled={Boolean(editingToolId)}
                    onChange={(e) => setToolKey(e.target.value)}
                    placeholder="留空自动生成，如 feishu_notify"
                    className="merchFieldInput font-mono text-xs disabled:opacity-60"
                  />
                </label>
              </div>

              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">工具分类</span>
                  <select
                    value={toolCategory}
                    onChange={(e) => setToolCategory(e.target.value as CustomToolCategory)}
                    className="merchFieldInput text-xs"
                  >
                    {Object.entries(CATEGORY_LABELS).map(([k, v]) => (
                      <option key={k} value={k}>
                        {v}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">HTTP 方法</span>
                  <select
                    value={toolMethod}
                    onChange={(e) => setToolMethod(e.target.value as CustomToolMethod)}
                    className="merchFieldInput font-mono text-xs"
                  >
                    <option value="POST">POST</option>
                    <option value="GET">GET</option>
                    <option value="PUT">PUT</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">超时（秒）</span>
                  <input
                    type="number"
                    min={2}
                    max={60}
                    value={toolTimeout}
                    onChange={(e) => setToolTimeout(Number(e.target.value) || 12)}
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
              </div>

              <label className="block">
                <span className="mb-1 block font-medium text-[#62625d]">目标端点地址 (http:// 或 https://) *</span>
                <input
                  type="url"
                  required
                  value={toolEndpoint}
                  onChange={(e) => setToolEndpoint(e.target.value)}
                  placeholder="https://open.feishu.cn/open-apis/bot/v2/hook/..."
                  className="merchFieldInput font-mono text-xs"
                />
              </label>

              <label className="block">
                <span className="mb-1 block font-medium text-[#62625d]">用途说明</span>
                <input
                  type="text"
                  value={toolDesc}
                  onChange={(e) => setToolDesc(e.target.value)}
                  placeholder="写清工具用途，方便团队成员与 MCP Agent 理解何时调用"
                  className="merchFieldInput text-xs"
                />
              </label>

              <label className="block">
                <span className="mb-1 block font-medium text-[#62625d]">
                  自定义请求头 Headers (JSON，Authorization/Token 保存后自动脱敏)
                </span>
                <textarea
                  rows={3}
                  value={toolHeadersText}
                  onChange={(e) => setToolHeadersText(e.target.value)}
                  className="merchFieldInput font-mono text-[11px]"
                />
              </label>

              <label className="block">
                <span className="mb-1 block font-medium text-[#62625d]">
                  请求体模板（支持变量 {'{{event}}'} {'{{trackingCode}}'} {'{{title}}'} {'{{accountName}}'} {'{{videoUrl}}'}）
                </span>
                <textarea
                  rows={4}
                  value={toolPayload}
                  onChange={(e) => setToolPayload(e.target.value)}
                  className="merchFieldInput font-mono text-[11px]"
                />
              </label>

              <div>
                <div className="mb-1.5 font-medium text-[#62625d]">触发时机（可多选）</div>
                <div className="flex flex-wrap gap-2">
                  {(Object.entries(EVENT_LABELS) as Array<[CustomToolEvent, string]>).map(([ev, lbl]) => {
                    const checked = toolEvents.includes(ev)
                    return (
                      <button
                        key={ev}
                        type="button"
                        onClick={() => toggleToolEvent(ev)}
                        className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition ${
                          checked
                            ? 'border-[#ea580c] bg-[#fff4ed] text-[#c2410c]'
                            : 'border-[#e4e4de] bg-[#fafaf8] text-[#62625d]'
                        }`}
                      >
                        {checked ? '✓ ' : ''}
                        {lbl}
                      </button>
                    )
                  })}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4 pt-1">
                <label className="flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={toolExposeMcp}
                    onChange={(e) => setToolExposeMcp(e.target.checked)}
                    className="accent-[#ea580c]"
                  />
                  <span>允许外部 MCP Agent 发现并调用</span>
                </label>
                <label className="flex cursor-pointer items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={toolEnabled}
                    onChange={(e) => setToolEnabled(e.target.checked)}
                    className="accent-[#ea580c]"
                  />
                  <span>保存后立即启用</span>
                </label>
              </div>

              {toolFormError && (
                <div className="rounded-lg border border-[#fecaca] bg-[#fef2f2] px-3 py-2 text-[11px] text-[#b91c1c]">
                  {toolFormError}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-1">
                <button
                  type="submit"
                  disabled={savingCustomTool}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-5 py-2 font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                >
                  <Plus className="h-4 w-4" />
                  {savingCustomTool ? '保存中...' : editingToolId ? '保存修改' : '注册自定义工具'}
                </button>
              </div>
            </form>
          </section>

          {/* 右侧：已注册工具列表 + 实时调用回执 */}
          <section className="space-y-4 rounded-2xl border border-[#e4e4de] bg-white p-5 lg:col-span-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-sm font-bold text-[#141413]">已配置的自定义工具 ({customTools.length})</h2>
                <p className="text-xs text-[#62625d]">支持随时启停、Dry-Run 模板演练、一键实发测试与 MCP 暴露</p>
              </div>
            </div>

            {customTools.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#d4d4d8] bg-[#fafaf8] px-4 py-12 text-center text-xs text-[#62625d]">
                <Wrench className="mx-auto mb-2 h-7 w-7 text-[#a1a1aa]" />
                尚未添加自定义工具。点击左侧任意开箱模板（如飞书机器人 / n8n Webhook）即可 10 秒完成接入。
              </div>
            ) : (
              <div className="space-y-3">
                {customTools.map((tool) => (
                  <div
                    key={tool.id}
                    className={`rounded-xl border p-3.5 text-xs ${
                      tool.enabled ? 'border-[#e4e4de] bg-[#fafaf8]' : 'border-[#e4e4de] bg-[#f4f4f5] opacity-70'
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-bold text-[#141413]">{tool.name}</span>
                          <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] text-[#fb923c]">
                            {tool.toolKey}
                          </span>
                          <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#62625d] border border-[#e4e4de]">
                            {tool.method}
                          </span>
                          {tool.exposeToMcp && (
                            <span className="rounded bg-[#dcfce7] px-1.5 py-0.5 text-[10px] font-semibold text-[#15803d]">
                              MCP 可调
                            </span>
                          )}
                        </div>
                        <div className="mt-1 truncate font-mono text-[11px] text-[#62625d]">
                          {tool.endpointUrl}
                        </div>
                        {tool.description && (
                          <div className="mt-0.5 text-[11px] text-[#62625d]">{tool.description}</div>
                        )}
                        <div className="mt-1.5 flex flex-wrap gap-1">
                          {tool.triggerEvents.map((ev) => (
                            <span
                              key={ev}
                              className="rounded-full bg-white px-2 py-0.5 text-[10px] text-[#62625d] border border-[#e4e4de]"
                            >
                              {EVENT_LABELS[ev] ?? ev}
                            </span>
                          ))}
                        </div>
                      </div>

                      <div className="flex shrink-0 items-center gap-1">
                        <button
                          type="button"
                          onClick={() => onUpdateCustomTool(tool.id, { enabled: !tool.enabled })}
                          title={tool.enabled ? '点击停用' : '点击启用'}
                          className={`rounded-lg border p-1.5 ${
                            tool.enabled
                              ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                              : 'border-[#e4e4de] bg-white text-[#62625d]'
                          }`}
                        >
                          <Power className="h-3.5 w-3.5" />
                        </button>
                        <button
                          type="button"
                          onClick={() => startEditTool(tool)}
                          className="rounded-lg border border-[#e4e4de] bg-white px-2 py-1 text-[11px] font-medium text-[#141413] hover:bg-[#efefeb]"
                        >
                          编辑
                        </button>
                        <button
                          type="button"
                          onClick={() => onDeleteCustomTool(tool.id)}
                          aria-label={`删除 ${tool.name}`}
                          className="rounded-lg border border-[#fecaca] bg-white p-1.5 text-[#b91c1c] hover:bg-[#fef2f2]"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-[#e4e4de] pt-2">
                      <span className="truncate text-[10px] text-[#62625d]">
                        最近状态：
                        <strong
                          className={
                            tool.lastTestStatus === 'ok'
                              ? 'text-[#15803d]'
                              : tool.lastTestStatus === 'failed'
                                ? 'text-[#b91c1c]'
                                : 'text-[#62625d]'
                          }
                        >
                          {tool.lastTestMessage || '尚未测试'}
                        </strong>
                      </span>
                      <div className="flex gap-1.5">
                        <button
                          type="button"
                          disabled={invokingToolId === tool.id}
                          onClick={() => onInvokeCustomTool(tool.id, true)}
                          className="rounded-lg border border-[#e4e4de] bg-white px-2.5 py-1 text-[11px] font-medium text-[#141413] hover:bg-[#efefeb]"
                        >
                          模板演练
                        </button>
                        <button
                          type="button"
                          disabled={invokingToolId === tool.id}
                          onClick={() => onInvokeCustomTool(tool.id, false)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                        >
                          <Play className="h-3 w-3 text-[#fb923c]" />
                          {invokingToolId === tool.id ? '发送中...' : '发送测试'}
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}

            {lastInvokeResult && (
              <div
                className={`rounded-xl border p-3.5 text-xs ${
                  lastInvokeResult.ok
                    ? 'border-[#bbf7d0] bg-[#f0fdf4]'
                    : 'border-[#fecaca] bg-[#fef2f2]'
                }`}
              >
                <div className="flex items-center justify-between font-bold text-[#141413]">
                  <span>
                    最近调用回执：{lastInvokeResult.toolName}{' '}
                    {lastInvokeResult.dryRun ? '(Dry-Run 演练)' : ''}
                  </span>
                  <span className="font-mono text-[11px]">
                    {lastInvokeResult.httpStatus ? `HTTP ${lastInvokeResult.httpStatus}` : ''}{' '}
                    {lastInvokeResult.latencyMs > 0 ? `${lastInvokeResult.latencyMs}ms` : ''}
                  </span>
                </div>
                <p className="mt-1 text-[11px] text-[#141413]">{lastInvokeResult.message}</p>
                {lastInvokeResult.renderedPayload && (
                  <pre className="mt-2 max-h-32 overflow-auto rounded-lg bg-white/90 p-2 font-mono text-[10px] text-[#141413] border border-[#e4e4de]">
                    {lastInvokeResult.renderedPayload}
                  </pre>
                )}
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================= Tab 4：系统运行参数、质检护栏与功能模块开关 ================= */}
      {activeTab === 'runtime' && sysDraft && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            onSaveSystemSettings(sysDraft)
          }}
          className="space-y-5"
        >
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* 本地媒体工具链与渲染参数 */}
            <section className="space-y-3 rounded-2xl border border-[#e4e4de] bg-white p-5 text-xs">
              <h3 className="text-sm font-bold text-[#141413]">本地媒体工具链与渲染参数</h3>
              <p className="text-[11px] text-[#62625d]">保存后立即生效，无需重启本地服务</p>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">FFmpeg 可执行路径</span>
                  <input
                    type="text"
                    value={sysDraft.ffmpegBin}
                    onChange={(e) => setSysDraft({ ...sysDraft, ffmpegBin: e.target.value })}
                    className="merchFieldInput font-mono text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">ffprobe 可执行路径</span>
                  <input
                    type="text"
                    value={sysDraft.ffprobeBin}
                    onChange={(e) => setSysDraft({ ...sysDraft, ffprobeBin: e.target.value })}
                    className="merchFieldInput font-mono text-xs"
                  />
                </label>
                <label className="block sm:col-span-2">
                  <span className="mb-1 block font-medium text-[#62625d]">本机 Whisper CLI 路径（可选离线转写）</span>
                  <input
                    type="text"
                    value={sysDraft.whisperBin}
                    onChange={(e) => setSysDraft({ ...sysDraft, whisperBin: e.target.value })}
                    className="merchFieldInput font-mono text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">默认成片画质</span>
                  <select
                    value={sysDraft.defaultResolution}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, defaultResolution: e.target.value as '540p' | '1080p' })
                    }
                    className="merchFieldInput text-xs"
                  >
                    <option value="540p">540×960 极速预览</option>
                    <option value="1080p">1080×1920 高清正式出片</option>
                  </select>
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">默认帧率 (FPS)</span>
                  <input
                    type="number"
                    min={15}
                    max={60}
                    value={sysDraft.defaultFps}
                    onChange={(e) => setSysDraft({ ...sysDraft, defaultFps: Number(e.target.value) || 24 })}
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">本地渲染最大并发数</span>
                  <input
                    type="number"
                    min={1}
                    max={8}
                    value={sysDraft.maxRenderConcurrency}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, maxRenderConcurrency: Number(e.target.value) || 1 })
                    }
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">实验报告最低起播样本门槛</span>
                  <input
                    type="number"
                    min={10}
                    max={100000}
                    value={sysDraft.minExperimentImpressions}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, minExperimentImpressions: Number(e.target.value) || 500 })
                    }
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
              </div>
            </section>

            {/* Harness 质检与预算护栏 */}
            <section className="space-y-3 rounded-2xl border border-[#e4e4de] bg-white p-5 text-xs">
              <div className="flex items-center gap-2">
                <Shield className="h-4 w-4 text-[#ea580c]" />
                <h3 className="text-sm font-bold text-[#141413]">Harness 质检策略、成本护栏与隐私模式</h3>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">质检及格分 (50-98)</span>
                  <input
                    type="number"
                    step="0.5"
                    min={50}
                    max={98}
                    value={sysDraft.defaultPassScore}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, defaultPassScore: Number(e.target.value) || 80 })
                    }
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">最大自动自愈轮数</span>
                  <input
                    type="number"
                    min={0}
                    max={5}
                    value={sysDraft.maxRepairRounds}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, maxRepairRounds: Number(e.target.value) || 0 })
                    }
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
                <label className="block">
                  <span className="mb-1 block font-medium text-[#62625d]">单批默认预算上限 (¥)</span>
                  <input
                    type="number"
                    step="0.5"
                    min={0}
                    max={10000}
                    value={sysDraft.defaultBudgetCapCny}
                    onChange={(e) =>
                      setSysDraft({ ...sysDraft, defaultBudgetCapCny: Number(e.target.value) || 0 })
                    }
                    className="merchFieldInput numTabular text-xs"
                  />
                </label>
              </div>

              <div className="space-y-2.5 pt-2">
                <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-2.5">
                  <div>
                    <div className="font-semibold text-[#141413]">开启渲染后自动自愈闭环</div>
                    <div className="text-[11px] text-[#62625d]">成片低于及格分时自动诊断修复并重渲</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={sysDraft.enableAutoRepair}
                    onChange={(e) => setSysDraft({ ...sysDraft, enableAutoRepair: e.target.checked })}
                    className="h-4 w-4 accent-[#ea580c]"
                  />
                </label>

                <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-2.5">
                  <div>
                    <div className="font-semibold text-[#141413]">第 7 维视觉质检启用外部 VLM 模型</div>
                    <div className="text-[11px] text-[#62625d]">关闭后将 100% 走本地 Pillow 确定性 CV 分析（零 Token 费用）</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={sysDraft.enableVlmVisualCheck}
                    onChange={(e) => setSysDraft({ ...sysDraft, enableVlmVisualCheck: e.target.checked })}
                    className="h-4 w-4 accent-[#ea580c]"
                  />
                </label>

                <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#fed7aa] bg-[#fffaf5] px-3.5 py-2.5">
                  <div>
                    <div className="font-semibold text-[#9a3412]">纯离线隐私模式（全局零外网请求）</div>
                    <div className="text-[11px] text-[#9a3412]">
                      开启后强制禁止外部大模型、云端 ASR、联网搜索与公网 Webhook 发包，所有功能仅在本机运行
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={sysDraft.featureFlags.enableOfflineOnlyMode}
                    onChange={(e) =>
                      setSysDraft({
                        ...sysDraft,
                        featureFlags: {
                          ...sysDraft.featureFlags,
                          enableOfflineOnlyMode: e.target.checked,
                        },
                      })
                    }
                    className="h-4 w-4 accent-[#ea580c]"
                  />
                </label>
              </div>
            </section>
          </div>

          {/* 侧边栏可选模块自由开关 */}
          <section className="rounded-2xl border border-[#e4e4de] bg-white p-5 text-xs">
            <h3 className="text-sm font-bold text-[#141413]">功能模块按需显示（精简导航工作台）</h3>
            <p className="mt-0.5 text-[11px] text-[#62625d]">
              只保留你日常真正需要的页面模块，关闭暂不使用的扩展功能可让左侧导航更加专注清晰
            </p>
            <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-3">
                <div>
                  <div className="font-semibold text-[#141413]">AI 爆品调研</div>
                  <div className="text-[11px] text-[#62625d]">联网搜索爆品频次与痛点统计</div>
                </div>
                <input
                  type="checkbox"
                  checked={sysDraft.featureFlags.enableDiscovery}
                  onChange={(e) =>
                    setSysDraft({
                      ...sysDraft,
                      featureFlags: { ...sysDraft.featureFlags, enableDiscovery: e.target.checked },
                    })
                  }
                  className="h-4 w-4 accent-[#ea580c]"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-3">
                <div>
                  <div className="font-semibold text-[#141413]">视频换人 / 主播复刻</div>
                  <div className="text-[11px] text-[#62625d]">车间内人物替换与 ComfyUI 锁商品工具</div>
                </div>
                <input
                  type="checkbox"
                  checked={sysDraft.featureFlags.enableCharacterSwap}
                  onChange={(e) =>
                    setSysDraft({
                      ...sysDraft,
                      featureFlags: { ...sysDraft.featureFlags, enableCharacterSwap: e.target.checked },
                    })
                  }
                  className="h-4 w-4 accent-[#ea580c]"
                />
              </label>

              <label className="flex cursor-pointer items-center justify-between rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-3">
                <div>
                  <div className="font-semibold text-[#141413]">高级工程与评测区</div>
                  <div className="text-[11px] text-[#62625d]">质检与自愈 / 多模型 Eval / CLI 与 MCP</div>
                </div>
                <input
                  type="checkbox"
                  checked={sysDraft.featureFlags.enableHarnessLab}
                  onChange={(e) =>
                    setSysDraft({
                      ...sysDraft,
                      featureFlags: { ...sysDraft.featureFlags, enableHarnessLab: e.target.checked },
                    })
                  }
                  className="h-4 w-4 accent-[#ea580c]"
                />
              </label>
            </div>

            <div className="mt-4 flex justify-end">
              <button
                type="submit"
                disabled={savingSystem}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-5 py-2.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
              >
                <Save className="h-4 w-4" />
                {savingSystem ? '保存并同步中...' : '保存全部运行参数与模块开关'}
              </button>
            </div>
          </section>
        </form>
      )}
    </div>
  )
}
