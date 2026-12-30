/** MerchFlow V2.0 运营级 API 客户端 */

import type { TtsPreviewResult } from '../types/merchFlowTypes'
import type {
  AccountProfileItem,
  AccountSavePayload,
  AsrProviderStatus,
  AttributionSummaryMetrics,
  BgmTrackItem,
  BucketType,
  CharacterSwapOverview,
  ClipBucketAssetItem,
  DemoStartResult,
  ExperimentGroupItem,
  ExperimentPreviewResult,
  ExperimentReportResult,
  ImportBatchCommitResult,
  ImportBatchPreviewResult,
  ImportBatchSummaryItem,
  ImportBatchUndoResult,
  OpsCockpitOverview,
  PublicationRecordItem,
  ScheduleSlotItem,
  SearchProvidersOverview,
  TrendDiscoveryRunItem,
  TtsHubOverview,
  V2TemplateMeta,
  VideoAsrBreakdownResult,
  VideoHubOverview,
  VideoPerformanceItem,
  VideoVariantItem,
  WinningGeneInsights,
} from '../types/v2Types'

const API_BASE = '/api'

async function reqJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
    ...init,
  })
  if (!res.ok) {
    let detail = `请求失败 (${res.status})`
    try {
      const err = await res.json()
      if (err?.detail) detail = typeof err.detail === 'string' ? err.detail : JSON.stringify(err.detail)
    } catch {
      // 忽略非 JSON 错误体
    }
    throw new Error(detail)
  }
  return (await res.json()) as T
}

export const v2Api = {
  // 多厂商语音合成中心（TTS Hub）
  listTtsHubProviders: () => reqJson<TtsHubOverview>('/tts/hub/providers'),

  saveTtsHubProvider: (payload: {
    providerId: string
    apiKey: string
    apiBase?: string
    model?: string
    voice?: string
    voiceDesignPrompt?: string
    optimizeTextPreview?: boolean
    audioFormat?: 'wav' | 'mp3'
    activate?: boolean
  }) =>
    reqJson<TtsHubOverview>('/tts/hub/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  activateTtsHubProvider: (providerId: string) =>
    reqJson<TtsHubOverview>(`/tts/hub/activate/${encodeURIComponent(providerId)}`, {
      method: 'POST',
    }),

  clearTtsHubProvider: (providerId: string) =>
    reqJson<TtsHubOverview>(`/tts/hub/config/${encodeURIComponent(providerId)}`, {
      method: 'DELETE',
    }),

  previewTtsHubProvider: (payload: {
    providerId: string
    text: string
    apiKey?: string
    apiBase?: string
    model?: string
    voice?: string
    voiceDesignPrompt?: string
    optimizeTextPreview?: boolean
  }) =>
    reqJson<TtsPreviewResult>('/tts/hub/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // 今日作战台 & 元数据
  getCockpit: () => reqJson<OpsCockpitOverview>('/v2/cockpit'),

  getMeta: () =>
    reqJson<{ templates: V2TemplateMeta[]; buckets: Array<{ id: BucketType; label: string }> }>(
      '/v2/meta',
    ),

  // 账号矩阵
  listAccounts: () => reqJson<AccountProfileItem[]>('/v2/accounts'),

  createAccount: (payload: AccountSavePayload) =>
    reqJson<AccountProfileItem>('/v2/accounts', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  updateAccount: (accountId: string, payload: AccountSavePayload) =>
    reqJson<AccountProfileItem>(`/v2/accounts/${encodeURIComponent(accountId)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  toggleAccount: (accountId: string) =>
    reqJson<AccountProfileItem>(`/v2/accounts/${encodeURIComponent(accountId)}/toggle`, {
      method: 'POST',
    }),

  deleteAccount: (accountId: string) =>
    reqJson<{ deleted: boolean }>(`/v2/accounts/${encodeURIComponent(accountId)}`, {
      method: 'DELETE',
    }),

  uploadAccountAvatar: (accountId: string, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return reqJson<AccountProfileItem>(`/v2/accounts/${encodeURIComponent(accountId)}/avatar`, {
      method: 'POST',
      body: fd,
    })
  },

  // 5 槽位分桶镜头库 & 长原片自动切镜
  listCampaignClips: (productId: string) =>
    reqJson<ClipBucketAssetItem[]>(`/v2/campaigns/${encodeURIComponent(productId)}/clips`),

  uploadClipToBucket: (productId: string, bucketType: BucketType, file: File) => {
    const fd = new FormData()
    fd.append('bucketType', bucketType)
    fd.append('file', file)
    return reqJson<ClipBucketAssetItem>(
      `/v2/campaigns/${encodeURIComponent(productId)}/clips/upload`,
      { method: 'POST', body: fd },
    )
  },

  autoSplitLongVideo: (productId: string, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return reqJson<{ createdCount: number; clips: ClipBucketAssetItem[] }>(
      `/v2/campaigns/${encodeURIComponent(productId)}/clips/autoSplit`,
      { method: 'POST', body: fd },
    )
  },

  getAsrStatus: () => reqJson<AsrProviderStatus>('/v2/asr/providers'),

  breakdownReferenceVideo: (
    productId: string,
    file: File,
    fallbackTranscript = '',
    alsoSplitToBuckets = true,
  ) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('fallbackTranscript', fallbackTranscript)
    fd.append('alsoSplitToBuckets', String(alsoSplitToBuckets))
    return reqJson<VideoAsrBreakdownResult>(
      `/v2/campaigns/${encodeURIComponent(productId)}/breakdownVideo`,
      { method: 'POST', body: fd },
    )
  },

  moveClipBucket: (clipId: string, bucketType: BucketType) =>
    reqJson<ClipBucketAssetItem>(`/v2/clips/${encodeURIComponent(clipId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ bucketType }),
    }),

  deleteClip: (clipId: string) =>
    reqJson<{ deleted: boolean }>(`/v2/clips/${encodeURIComponent(clipId)}`, {
      method: 'DELETE',
    }),

  // 矩阵去重成片、追裂与高速审片
  listVariants: (params?: { reviewStatus?: string; productId?: string; accountId?: string }) => {
    const qs = new URLSearchParams()
    if (params?.reviewStatus) qs.set('reviewStatus', params.reviewStatus)
    if (params?.productId) qs.set('productId', params.productId)
    if (params?.accountId) qs.set('accountId', params.accountId)
    const str = qs.toString()
    return reqJson<VideoVariantItem[]>(`/v2/variants${str ? `?${str}` : ''}`)
  },

  batchGenerateMatrix: (payload: {
    productId: string
    accountIds: string[]
    countPerAccount: number
    templateOverride: 'accountDefault' | 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
    bgmTone: 'upbeat' | 'warm' | 'minimal'
    bgmTrackId?: string
    enableAntiDupPerturb: boolean
    fastPreview: boolean
  }) =>
    reqJson<VideoVariantItem[]>('/v2/variants/batchGenerate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  forkWinner: (
    variantId: string,
    payload: { count: number; accountIds?: string[]; lockHookClip?: boolean; fastPreview?: boolean },
  ) =>
    reqJson<VideoVariantItem[]>(`/v2/variants/${encodeURIComponent(variantId)}/forkWinner`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  reviewVariant: (
    variantId: string,
    payload: { reviewStatus: 'pending' | 'approved' | 'rejected' | 'discarded'; reviewNote: string },
  ) =>
    reqJson<VideoVariantItem>(`/v2/variants/${encodeURIComponent(variantId)}/review`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  tweakAndRerenderVariant: (
    variantId: string,
    payload: {
      publishCaption?: string
      templateId?: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
      bgmTrackId?: string
      bgmTone?: 'upbeat' | 'warm' | 'minimal'
      scenes?: Array<{
        role: string
        headline: string
        badgeText: string
        narration: string
        clipId?: string | null
        durationSec?: number
      }>
      expectedVersion?: number
      saveAsNewVersion?: boolean
      fastPreview?: boolean
    },
  ) =>
    reqJson<VideoVariantItem>(`/v2/variants/${encodeURIComponent(variantId)}/tweakAndRerender`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // P1 真实带货 BGM 音频曲库
  listBgmTracks: () => reqJson<BgmTrackItem[]>('/v2/bgm'),

  uploadBgmTrack: (file: File, name = '', category = 'upbeat', setAsDefault = true) => {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('name', name)
    fd.append('category', category)
    fd.append('setAsDefault', String(setAsDefault))
    return reqJson<BgmTrackItem>('/v2/bgm/upload', { method: 'POST', body: fd })
  },

  setDefaultBgmTrack: (trackId: string) =>
    reqJson<BgmTrackItem>(`/v2/bgm/${encodeURIComponent(trackId)}/default`, { method: 'POST' }),

  deleteBgmTrack: (trackId: string) =>
    reqJson<{ deleted: boolean }>(`/v2/bgm/${encodeURIComponent(trackId)}`, { method: 'DELETE' }),

  getScheduleZipUrl: (publishDate?: string) =>
    `${API_BASE}/v2/schedule/exportZip${publishDate ? `?publishDate=${encodeURIComponent(publishDate)}` : ''}`,

  // 错峰排期日历与结构化导出
  listSchedule: (startDate?: string) =>
    reqJson<ScheduleSlotItem[]>(
      `/v2/schedule${startDate ? `?startDate=${encodeURIComponent(startDate)}` : ''}`,
    ),

  autoFillSchedule: (payload: { startDate?: string; days?: number }) =>
    reqJson<ScheduleSlotItem[]>('/v2/schedule/autoFill', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  deleteScheduleSlot: (slotId: string) =>
    reqJson<{ deleted: boolean }>(`/v2/schedule/${encodeURIComponent(slotId)}`, {
      method: 'DELETE',
    }),

  exportScheduleBundles: (publishDate?: string) =>
    reqJson<{ exportedCount: number; exportRootDir: string; items: Array<Record<string, string>> }>(
      `/v2/schedule/export${publishDate ? `?publishDate=${encodeURIComponent(publishDate)}` : ''}`,
      { method: 'POST' },
    ),

  // 单视频真实归因与 V3.1 严谨 CSV 预览 / 确认 / 撤销
  listAttribution: (includeDemo = false) =>
    reqJson<VideoPerformanceItem[]>(`/v2/attribution${includeDemo ? '?includeDemo=true' : ''}`),

  getAttributionSummary: (includeDemo = false) =>
    reqJson<AttributionSummaryMetrics>(`/v2/attribution/summary${includeDemo ? '?includeDemo=true' : ''}`),

  getWinningGenes: (productId?: string) =>
    reqJson<WinningGeneInsights>(
      `/v2/attribution/genes${productId ? `?productId=${encodeURIComponent(productId)}` : ''}`,
    ),

  addAttribution: (payload: {
    videoVariantId: string
    recordedDate?: string
    platform?: string
    accountId?: string
    impressions: number
    hookRetention3s: number
    completionRate: number
    clicks: number
    orders: number
    gmv: number
    adSpend: number | null
    spendMissing?: boolean
    sourceLabel?: string
  }) =>
    reqJson<VideoPerformanceItem>('/v2/attribution', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  previewAttributionCsv: (params: {
    file?: File
    csvText?: string
    platform?: string
    accountId?: string
    sourceLabel?: string
    isDemo?: boolean
  }) => {
    const fd = new FormData()
    if (params.file) fd.append('file', params.file)
    if (params.csvText) fd.append('csvText', params.csvText)
    fd.append('platform', params.platform || 'douyin')
    fd.append('accountId', params.accountId || '')
    fd.append('sourceLabel', params.sourceLabel || 'CSV日明细导入')
    fd.append('isDemo', String(Boolean(params.isDemo)))
    return reqJson<ImportBatchPreviewResult>('/v2/attribution/imports/preview', {
      method: 'POST',
      body: fd,
    })
  },

  commitAttributionBatch: (
    batchId: string,
    payload: {
      idempotencyKey?: string
      allowUpdates?: boolean
      resolutions?: Array<{ rowId: string; action: 'commit' | 'skip'; selectedVariantId?: string }>
    },
  ) =>
    reqJson<ImportBatchCommitResult>(`/v2/attribution/imports/${encodeURIComponent(batchId)}/commit`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  undoAttributionBatch: (batchId: string) =>
    reqJson<ImportBatchUndoResult>(`/v2/attribution/imports/${encodeURIComponent(batchId)}/undo`, {
      method: 'POST',
    }),

  listAttributionImportBatches: () => reqJson<ImportBatchSummaryItem[]>('/v2/attribution/imports'),

  // V3.1 人工/渠道确认发布登记
  listPublications: (videoVariantId?: string) =>
    reqJson<PublicationRecordItem[]>(
      `/v2/publications${videoVariantId ? `?videoVariantId=${encodeURIComponent(videoVariantId)}` : ''}`,
    ),

  confirmPublication: (payload: {
    videoVariantId: string
    accountId?: string
    platform?: string
    remotePostId?: string
    publishedAt?: string
    receiptNote?: string
  }) =>
    reqJson<PublicationRecordItem>('/v2/publications/confirm', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // V3.1 离线 180 秒首片演示 & 只换前 3 秒单变量对照实验
  startOfflineDemo: () =>
    reqJson<DemoStartResult>('/v2/demo/start', {
      method: 'POST',
    }),

  previewExperiment: (payload: {
    productId: string
    accountId: string
    name?: string
    hookClipIds?: string[]
    templateId?: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
    bgmTrackId?: string
    bgmTone?: 'upbeat' | 'warm' | 'minimal'
    voiceProvider?: string
    seed?: number
    fastPreview?: boolean
  }) =>
    reqJson<ExperimentPreviewResult>('/v2/experiments/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  createExperiment: (payload: {
    productId: string
    accountId: string
    name?: string
    hookClipIds?: string[]
    templateId?: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
    bgmTrackId?: string
    bgmTone?: 'upbeat' | 'warm' | 'minimal'
    voiceProvider?: string
    seed?: number
    budgetCapCny?: number
    fastPreview?: boolean
  }) =>
    reqJson<ExperimentGroupItem>('/v2/experiments', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listExperiments: () => reqJson<ExperimentGroupItem[]>('/v2/experiments'),

  getExperimentReport: (experimentId: string, minImpressions = 500) =>
    reqJson<ExperimentReportResult>(
      `/v2/experiments/${encodeURIComponent(experimentId)}/report?minImpressions=${minImpressions}`,
    ),

  importAttributionCsv: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return reqJson<{
      totalRows: number
      matchedCount: number
      unmatchedSamples: string[]
      records: VideoPerformanceItem[]
    }>('/v2/attribution/importCsv', { method: 'POST', body: fd })
  },

  // 多厂商视频生成大模型中心（Video Gen Hub）
  listVideoProviders: () => reqJson<VideoHubOverview>('/videoModels/providers'),

  saveVideoProvider: (payload: {
    providerId: string
    apiKey: string
    apiBase?: string
    model?: string
    aspectRatio?: '9:16' | '16:9' | '1:1'
    durationSec?: number
    resolution?: '480p' | '720p' | '1080p'
    activate?: boolean
  }) =>
    reqJson<VideoHubOverview>('/videoModels/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  activateVideoProvider: (providerId: string) =>
    reqJson<VideoHubOverview>(`/videoModels/activate/${encodeURIComponent(providerId)}`, {
      method: 'POST',
    }),

  clearVideoProvider: (providerId: string) =>
    reqJson<VideoHubOverview>(`/videoModels/config/${encodeURIComponent(providerId)}`, {
      method: 'DELETE',
    }),

  generateAiVideoClip: (payload: {
    productId: string
    bucketType: BucketType
    prompt: string
    referenceClipId?: string | null
    aspectRatio?: '9:16' | '16:9' | '1:1'
    durationSec?: number
  }) =>
    reqJson<{
      ok: boolean
      providerUsed: string
      modelUsed: string
      taskId: string
      clip: ClipBucketAssetItem | null
      message: string
    }>('/videoModels/generateClip', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // P2 视频角色替换 & 账号专属主播对口型复刻
  listCharacterSwapProviders: () =>
    reqJson<CharacterSwapOverview>('/videoModels/characterSwap/providers'),

  saveCharacterSwapConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    model?: string
    activate?: boolean
  }) =>
    reqJson<CharacterSwapOverview>('/videoModels/characterSwap/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  generateCharacterSwapClip: (payload: {
    productId: string
    accountId: string
    bucketType: BucketType
    mode: 'lipSync' | 'characterSwap'
    sourceClipId?: string | null
    narration?: string
    prompt?: string
    providerId?: string
  }) =>
    reqJson<{
      ok: boolean
      providerUsed: string
      modelUsed: string
      mode: string
      clip: ClipBucketAssetItem
      message: string
    }>('/videoModels/characterSwap/generate', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // P3 AI 联网搜索爆品与消费者痛点交叉统计
  listSearchProviders: () => reqJson<SearchProvidersOverview>('/v2/discovery/providers'),

  saveSearchProviderConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    activate?: boolean
  }) =>
    reqJson<SearchProvidersOverview>('/v2/discovery/config', {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  clearSearchProviderConfig: (providerId: string) =>
    reqJson<SearchProvidersOverview>(`/v2/discovery/config/${encodeURIComponent(providerId)}`, {
      method: 'DELETE',
    }),

  listDiscoveryRuns: () => reqJson<TrendDiscoveryRunItem[]>('/v2/discovery/runs'),

  runTrendDiscovery: (payload: {
    category: string
    keyword: string
    priceMin: number
    priceMax: number
    manualCorpus?: string
    providerId?: string
  }) =>
    reqJson<TrendDiscoveryRunItem>('/v2/discovery/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  adoptDiscoveredProduct: (payload: {
    title: string
    category: string
    price: number
    commissionRate: number
    sellingPoints: string[]
    corePainPoint?: string
    hookSample?: string
  }) =>
    reqJson<{
      adopted: boolean
      productId: string
      productTitle: string
      aiScore: number
      breakdownId: string | null
    }>('/v2/discovery/adopt', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
