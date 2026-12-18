/** MerchFlow V3.0 Agent Harness API 客户端 */

import type {
  EvalBenchmarkRunItem,
  EvalCandidateSpec,
  EvalPresetsResponse,
  HarnessOverview,
  HarnessRunItem,
  McpToolsMetaResponse,
  VerificationReport,
} from '../types/harnessTypes'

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

export const harnessApi = {
  getOverview: () => reqJson<HarnessOverview>('/harness/overview'),

  listRuns: (videoVariantId?: string) =>
    reqJson<HarnessRunItem[]>(
      `/harness/runs${videoVariantId ? `?videoVariantId=${encodeURIComponent(videoVariantId)}` : ''}`,
    ),

  verifyVariant: (variantId: string, passScoreThreshold = 80) =>
    reqJson<VerificationReport>(
      `/harness/verify/${encodeURIComponent(variantId)}?passScoreThreshold=${passScoreThreshold}`,
      { method: 'POST' },
    ),

  repairVariant: (
    variantId: string,
    payload?: {
      maxRepairRounds?: number
      passScoreThreshold?: number
      fastPreview?: boolean
      bgmTone?: 'upbeat' | 'warm' | 'minimal'
      forceRerenderFirst?: boolean
      humanFeedback?: string
    },
  ) =>
    reqJson<HarnessRunItem>(`/harness/repair/${encodeURIComponent(variantId)}`, {
      method: 'POST',
      body: JSON.stringify({
        maxRepairRounds: payload?.maxRepairRounds ?? 2,
        passScoreThreshold: payload?.passScoreThreshold ?? 80,
        fastPreview: payload?.fastPreview ?? true,
        bgmTone: payload?.bgmTone ?? 'upbeat',
        forceRerenderFirst: payload?.forceRerenderFirst ?? false,
        humanFeedback: payload?.humanFeedback ?? '',
      }),
    }),

  getEvalPresets: () => reqJson<EvalPresetsResponse>('/harness/eval/presets'),

  listEvalRuns: () => reqJson<EvalBenchmarkRunItem[]>('/harness/eval/runs'),

  runEval: (payload: {
    name?: string
    productId?: string
    accountId?: string
    includeRepairLoop: boolean
    maxRepairRounds?: number
    passScoreThreshold?: number
    fastPreview?: boolean
    candidates: EvalCandidateSpec[]
  }) =>
    reqJson<EvalBenchmarkRunItem>('/harness/eval/run', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runEvalSuite: (payload: {
    name?: string
    productIds: string[]
    maxProducts?: number
    includeRepairLoop: boolean
    maxRepairRounds?: number
    passScoreThreshold?: number
    fastPreview?: boolean
    candidates: EvalCandidateSpec[]
  }) =>
    reqJson<EvalBenchmarkRunItem>('/harness/eval/suite', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getMcpMeta: () => reqJson<McpToolsMetaResponse>('/harness/mcp/tools'),

  callMcpJsonRpc: (payload: {
    jsonrpc: '2.0'
    id: number | string
    method: string
    params?: Record<string, unknown>
  }) =>
    reqJson<Record<string, unknown>>('/harness/mcp', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}
