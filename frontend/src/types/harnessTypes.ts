/** MerchFlow V3.0 Agent Harness 前端类型定义 */

export interface VerifierCheckItem {
  checkId: string
  name: string
  weight: number
  score: number
  passed: boolean
  blocking: boolean
  detail: string
  metrics: Record<string, unknown>
  suggestions: string[]
}

export interface VerificationReport {
  videoVariantId: string
  passed: boolean
  totalScore: number
  passScoreThreshold: number
  blockingFailures: string[]
  warningIssues: string[]
  checks: VerifierCheckItem[]
  checkedAt: string
}

export interface HarnessTraceRound {
  round: number
  phase: string
  score: number
  passed: boolean
  blockingFailures: string[]
  warningIssues: string[]
  checks: VerifierCheckItem[]
  repairActions: string[]
  humanFeedback?: string
  renderMs: number
  verifyMs: number
  timestamp: string
}

export interface HarnessRunItem {
  id: string
  videoVariantId: string
  triggerSource: string
  maxRepairRounds: number
  passScoreThreshold: number
  finalStatus: 'running' | 'passed' | 'repaired' | 'needsAttention'
  initialScore: number
  finalScore: number
  attemptCount: number
  repaired: number
  totalDurationMs: number
  trace: HarnessTraceRound[]
  summary: string
  createdAt: string
}

export interface HarnessOverview {
  totalCheckedVariants: number
  passedFirstTryCount: number
  repairedCount: number
  needsAttentionCount: number
  passAt1Rate: number
  finalPassRate: number
  avgHarnessScore: number
  totalHarnessRuns: number
  totalEvalRuns: number
  mcpToolCount: number
  recentRuns: HarnessRunItem[]
}

export interface EvalCandidateSpec {
  label: string
  llmProviderId: string
  llmModel?: string | null
  ttsProviderId: string
  ttsModel?: string | null
  ttsVoice?: string | null
  templateId: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
}

export interface EvalCandidateResult {
  rank: number
  isSuite?: boolean
  sampleCount?: number
  label: string
  llmProviderId: string
  llmUsedLabel: string
  ttsProviderId: string
  ttsUsedLabel: string
  templateId: string
  status: 'passed' | 'repaired' | 'failed' | 'skipped'
  passAt1: boolean
  passFinal: boolean
  passAt1Rate?: number
  finalPassRate?: number
  initialScore: number
  finalScore: number
  scoreStdDev?: number
  repairAttempts: number
  scriptLatencyMs: number
  renderLatencyMs: number
  verifyLatencyMs: number
  totalLatencyMs: number
  p50LatencyMs?: number
  p95LatencyMs?: number
  estimatedCostCny: number
  totalEstimatedCostCny?: number
  costBasis: string
  complianceIssuesFound: number
  outputDurationSec: number
  fileSizeKb: number
  sampleVideoUrl: string | null
  sampleCoverUrl: string | null
  variantId: string | null
  checksSummary?: Array<{
    checkId: string
    name: string
    score: number
    weight: number
    passed: boolean
  }>
  perProductBreakdown?: Array<{
    productId: string
    productTitle: string
    passAt1: boolean
    finalScore: number
    totalLatencyMs: number
    sampleVideoUrl: string | null
  }>
  note: string
}

export interface EvalBenchmarkRunItem {
  id: string
  name: string
  productId: string
  productTitle: string
  accountId: string
  status: string
  includeRepairLoop: number
  passScoreThreshold: number
  candidateCount: number
  winnerLabel: string
  results: EvalCandidateResult[]
  markdownReport: string
  totalDurationMs: number
  createdAt: string
}

export interface EvalPresetsResponse {
  defaultCandidates: EvalCandidateSpec[]
  configuredLlms: Array<{ providerId: string; model: string; isActive: boolean }>
  configuredTts: Array<{ providerId: string; model: string; voice: string; isActive: boolean }>
  availableLlmProviders: Array<{ providerId: string; displayName: string; defaultModel: string }>
  availableTtsProviders: Array<{ providerId: string; displayName: string; defaultVoice: string }>
  templates: Array<'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'>
}

export interface McpToolSchema {
  name: string
  description: string
  inputSchema: Record<string, unknown>
}

export interface McpToolsMetaResponse {
  tools: McpToolSchema[]
  resources: Array<{ uri: string; name: string; description: string; mimeType: string }>
  clientConfig: {
    serverName: string
    protocolVersion: string
    httpEndpoint: string
    stdioCommand: string
    claudeOrCursorConfig: Record<string, unknown>
    cliExamples: string[]
  }
}
