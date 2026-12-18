/** MerchFlow V2.0 运营级 API 客户端 */

import type { TtsPreviewResult } from '../types/merchFlowTypes'
import type {
  AccountProfileItem,
  AccountSavePayload,
  AsrProviderStatus,
  BucketType,
  ClipBucketAssetItem,
  OpsCockpitOverview,
  ScheduleSlotItem,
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

  // 单视频真实归因与原样 CSV 自动对账
  listAttribution: () => reqJson<VideoPerformanceItem[]>('/v2/attribution'),

  getWinningGenes: (productId?: string) =>
    reqJson<WinningGeneInsights>(
      `/v2/attribution/genes${productId ? `?productId=${encodeURIComponent(productId)}` : ''}`,
    ),

  addAttribution: (payload: {
    videoVariantId: string
    impressions: number
    hookRetention3s: number
    completionRate: number
    clicks: number
    orders: number
    gmv: number
    adSpend: number
    sourceLabel?: string
  }) =>
    reqJson<VideoPerformanceItem>('/v2/attribution', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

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
}
