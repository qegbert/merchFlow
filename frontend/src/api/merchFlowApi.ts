/** MerchFlow API 客户端与 SSE 实时事件流封装 */

import type {
  ChannelAdapterMeta,
  DashboardOverview,
  DistributionJobItem,
  FfmpegCapabilities,
  LlmProvidersOverview,
  LlmTestResult,
  MediaAssetItem,
  MimoModelMeta,
  PerformanceRecordItem,
  ProductCreatePayload,
  ProductItem,
  PublishKitResult,
  ReferenceBreakdownItem,
  RenderTaskItem,
  RenderTemplateMeta,
  ScoringWeights,
  ScriptVariantItem,
  StoryboardDsl,
  StrategyRuleItem,
  StrategySimulateResult,
  TtsConfigOverview,
  TtsPreviewResult,
  VoiceOptionMeta,
  WinningGeneProfile,
  WorkflowRunResult,
  WorkflowTemplateItem,
} from '../types/merchFlowTypes'

const API_BASE = '/api'

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!response.ok) {
    let detail = `请求失败 (${response.status})`
    try {
      const errJson = await response.json()
      if (errJson?.detail) {
        detail = typeof errJson.detail === 'string' ? errJson.detail : JSON.stringify(errJson.detail)
      }
    } catch {
      // 忽略非 JSON 错误体
    }
    throw new Error(detail)
  }
  return (await response.json()) as T
}

export const merchFlowApi = {
  // 总览工作台
  getOverview: () => requestJson<DashboardOverview>('/dashboard/overview'),

  // 选品中心
  listProducts: (params?: {
    category?: string
    minCommission?: number
    maxReturnRate?: number
    onlyWithViral?: boolean
  }) => {
    const query = new URLSearchParams()
    if (params?.category && params.category !== '全类目') query.set('category', params.category)
    if (params?.minCommission !== undefined) query.set('minCommission', String(params.minCommission))
    if (params?.maxReturnRate !== undefined) query.set('maxReturnRate', String(params.maxReturnRate))
    if (params?.onlyWithViral) query.set('onlyWithViral', 'true')
    const qs = query.toString()
    return requestJson<ProductItem[]>(`/products${qs ? `?${qs}` : ''}`)
  },

  createProduct: (payload: ProductCreatePayload) =>
    requestJson<ProductItem>('/products', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  recalculateScores: (weights: ScoringWeights) =>
    requestJson<ProductItem[]>('/products/recalculate', {
      method: 'POST',
      body: JSON.stringify(weights),
    }),

  importProductsCsv: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return requestJson<{ importedCount: number; products: ProductItem[] }>('/products/importCsv', {
      method: 'POST',
      body: formData,
    })
  },

  // 爆款实验室
  listBreakdowns: (productId?: string) =>
    requestJson<ReferenceBreakdownItem[]>(
      `/viral/breakdowns${productId ? `?productId=${encodeURIComponent(productId)}` : ''}`,
    ),

  createBreakdown: (payload: { productId: string; sourceLabel: string; rawTranscript: string }) =>
    requestJson<ReferenceBreakdownItem>('/viral/breakdown', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  uploadReferenceVideoBreakdown: (productId: string, file: File, hintTranscript = '') => {
    const formData = new FormData()
    formData.append('productId', productId)
    formData.append('hintTranscript', hintTranscript)
    formData.append('file', file)
    return requestJson<ReferenceBreakdownItem>('/viral/breakdownVideo', {
      method: 'POST',
      body: formData,
    })
  },

  listScripts: (productId?: string) =>
    requestJson<ScriptVariantItem[]>(
      `/viral/scripts${productId ? `?productId=${encodeURIComponent(productId)}` : ''}`,
    ),

  generateScripts: (payload: {
    productId: string
    breakdownId?: string | null
    count: number
    styles: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    enableComplianceFilter: boolean
    useWinningGene?: boolean
  }) =>
    requestJson<ScriptVariantItem[]>('/viral/scripts/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateScript: (scriptId: string, payload: { title?: string; scenesDsl: StoryboardDsl }) =>
    requestJson<ScriptVariantItem>(`/viral/scripts/${scriptId}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  // 视频批量工厂
  getRenderTemplates: () =>
    requestJson<{
      templates: RenderTemplateMeta[]
      voices: VoiceOptionMeta[]
      mimoModels: MimoModelMeta[]
      mimoVoices: VoiceOptionMeta[]
      ffmpeg: FfmpegCapabilities
    }>('/renders/templates'),

  listRenderTasks: () => requestJson<RenderTaskItem[]>('/renders'),

  submitBatchRender: (payload: {
    scriptIds: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    bgmTone: 'upbeat' | 'warm' | 'minimal'
    voiceProvider: 'auto' | 'mimoTts' | 'edgeTts' | 'offlineSynth'
    voiceName: string
    mimoModel?: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voiceDesignPrompt?: string
    useProductAssets: boolean
    useFastPreviewResolution: boolean
  }) =>
    requestJson<RenderTaskItem[]>('/renders/batch', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 商品实拍素材资产库
  listMediaAssets: (productId?: string) =>
    requestJson<MediaAssetItem[]>(
      `/assets${productId ? `?productId=${encodeURIComponent(productId)}` : ''}`,
    ),

  uploadMediaAsset: (productId: string, file: File) => {
    const formData = new FormData()
    formData.append('productId', productId)
    formData.append('file', file)
    return requestJson<MediaAssetItem>('/assets/upload', {
      method: 'POST',
      body: formData,
    })
  },

  deleteMediaAsset: (assetId: string) =>
    requestJson<{ deleted: boolean; assetId: string }>(`/assets/${assetId}`, {
      method: 'DELETE',
    }),

  // 投流策略规则与 MAB 回测沙箱
  listStrategyRules: () => requestJson<StrategyRuleItem[]>('/strategy/rules'),

  createStrategyRule: (payload: {
    name: string
    ruleType: 'stopLoss' | 'scaleUp' | 'budgetCap'
    enabled: boolean
    minSpend: number
    roiThreshold: number
    minOrders: number
    budgetAdjustPercent: number
    description: string
  }) =>
    requestJson<StrategyRuleItem>('/strategy/rules', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  toggleStrategyRule: (ruleId: string) =>
    requestJson<StrategyRuleItem>(`/strategy/rules/${ruleId}/toggle`, {
      method: 'POST',
    }),

  deleteStrategyRule: (ruleId: string) =>
    requestJson<{ deleted: boolean }>(`/strategy/rules/${ruleId}`, {
      method: 'DELETE',
    }),

  simulateStrategy: (payload: {
    dailyBudget: number
    days: number
    targetRoi: number
    enableMabAllocation: boolean
    seed: number
  }) =>
    requestJson<StrategySimulateResult>('/strategy/simulate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 主流大模型 API Key 接入管理
  getLlmProviders: () => requestJson<LlmProvidersOverview>('/llm/providers'),

  saveLlmConfig: (payload: {
    providerId: string
    apiKey: string
    model?: string
    apiBase?: string
    activate?: boolean
  }) =>
    requestJson<LlmProvidersOverview>('/llm/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  activateLlmProvider: (providerId: string) =>
    requestJson<LlmProvidersOverview>(`/llm/activate/${encodeURIComponent(providerId)}`, {
      method: 'POST',
    }),

  clearLlmProvider: (providerId: string) =>
    requestJson<LlmProvidersOverview>(`/llm/config/${encodeURIComponent(providerId)}`, {
      method: 'DELETE',
    }),

  testLlmConnection: (payload: {
    providerId: string
    apiKey: string
    model?: string
    apiBase?: string
  }) =>
    requestJson<LlmTestResult>('/llm/test', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 小米 MiMo-TTS 语音合成配置、声音克隆与试听
  getTtsConfig: () => requestJson<TtsConfigOverview>('/tts/config'),

  saveTtsConfig: (payload: {
    apiKey: string
    apiBase?: string
    model: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voice: string
    voiceDesignPrompt: string
    optimizeTextPreview: boolean
    audioFormat: 'wav' | 'mp3'
  }) =>
    requestJson<TtsConfigOverview>('/tts/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  clearTtsApiKey: () =>
    requestJson<TtsConfigOverview>('/tts/config/key', { method: 'DELETE' }),

  uploadVoiceCloneSample: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return requestJson<TtsConfigOverview>('/tts/voiceCloneSample', {
      method: 'POST',
      body: formData,
    })
  },

  previewMimoTts: (payload: {
    text: string
    model?: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voice?: string
    voiceDesignPrompt?: string
    optimizeTextPreview?: boolean
    apiKey?: string
  }) =>
    requestJson<TtsPreviewResult>('/tts/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  retryRenderTask: (taskId: string) =>
    requestJson<RenderTaskItem>(`/renders/${taskId}/retry`, { method: 'POST' }),

  generatePublishKit: (taskId: string) =>
    requestJson<PublishKitResult>(`/renders/${encodeURIComponent(taskId)}/publishKit`, {
      method: 'POST',
    }),

  quickLaunchPipeline: (payload: {
    productId: string
    referenceTranscript: string
    scriptCount: number
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    autoRender: boolean
  }) =>
    requestJson<{
      breakdown: ReferenceBreakdownItem
      scripts: ScriptVariantItem[]
      renderTasks: RenderTaskItem[]
    }>('/renders/quickLaunch', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 分发插件调度
  listAdapters: () => requestJson<ChannelAdapterMeta[]>('/distributions/adapters'),

  listDistributions: () => requestJson<DistributionJobItem[]>('/distributions'),

  createDistribution: (payload: {
    renderTaskId: string
    adapterName: string
    accountRef: string
    caption: string
    hashtags: string[]
    scheduledAt: string
    delayMinutes?: number
  }) =>
    requestJson<DistributionJobItem>('/distributions', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runDistributionNow: (jobId: string) =>
    requestJson<DistributionJobItem>(`/distributions/${encodeURIComponent(jobId)}/runNow`, {
      method: 'POST',
    }),

  // 全自动工作流模板
  listWorkflows: () => requestJson<WorkflowTemplateItem[]>('/workflows'),

  createWorkflow: (payload: {
    name: string
    description: string
    minAiScore: number
    topProductLimit: number
    scriptCountPerProduct: number
    styles: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    voiceProvider: 'auto' | 'edgeTts' | 'offlineSynth'
    autoDistributeAdapter: string
    scheduleDelayMinutes: number
    useWinningGene: boolean
  }) =>
    requestJson<WorkflowTemplateItem>('/workflows', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteWorkflow: (workflowId: string) =>
    requestJson<{ deleted: boolean }>(`/workflows/${encodeURIComponent(workflowId)}`, {
      method: 'DELETE',
    }),

  runWorkflow: (workflowId: string) =>
    requestJson<WorkflowRunResult>(`/workflows/${encodeURIComponent(workflowId)}/run`, {
      method: 'POST',
    }),

  // 实盘/CSV 效果回流与高转化基因画像
  listPerformanceMetrics: () => requestJson<PerformanceRecordItem[]>('/strategy/metrics'),

  importPerformanceCsv: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    return requestJson<PerformanceRecordItem[]>('/strategy/metrics/importCsv', {
      method: 'POST',
      body: formData,
    })
  },

  getWinningGeneProfile: () => requestJson<WinningGeneProfile>('/strategy/geneProfile'),
}

/** 订阅单条渲染任务的 SSE 实时进度与编译日志 */
export function subscribeRenderTaskEvents(
  taskId: string,
  onMessage: (payload: Record<string, unknown>) => void,
): () => void {
  const source = new EventSource(`${API_BASE}/renders/${encodeURIComponent(taskId)}/events`)
  source.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data) as Record<string, unknown>
      onMessage(parsed)
      if (parsed.status === 'completed' || parsed.status === 'failed') {
        source.close()
      }
    } catch {
      // 忽略心跳或无法解析的事件
    }
  }
  source.onerror = () => {
    source.close()
  }
  return () => source.close()
}
