/** MerchFlow V2.0 真实运营级前端类型定义 */

import type { FfmpegCapabilities, VoiceOptionMeta } from './merchFlowTypes'

export interface TtsHubProviderItem {
  providerId: string
  displayName: string
  region: string
  protocol: string
  requiresApiKey: boolean
  supportsVoiceDesign: boolean
  supportsVoiceClone: boolean
  defaultBaseUrl: string
  defaultModel: string
  models: Array<{ id: string; name: string; description: string }>
  defaultVoice: string
  voices: VoiceOptionMeta[]
  keyPlaceholder: string
  docHint: string
  hasApiKey: boolean
  maskedApiKey: string
  configuredBaseUrl: string
  configuredModel: string
  configuredVoice: string
  voiceDesignPrompt: string
  voiceCloneSampleName: string
  hasVoiceCloneSample: boolean
  optimizeTextPreview: boolean
  audioFormat: 'wav' | 'mp3'
  isActive: boolean
}

export interface TtsHubOverview {
  activeProviderId: string
  activeDisplayName: string
  activeModel: string
  activeVoice: string
  providers: TtsHubProviderItem[]
}

export interface AccountProfileItem {
  id: string
  name: string
  niche: string
  personaPrompt: string
  ttsProviderId: string
  ttsModel: string
  ttsVoice: string
  ttsDesignPrompt: string
  defaultTemplate: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  dailyTarget: number
  timeSlots: string[]
  cooldownHours: number
  avatarUrl?: string
  isDemo?: number
  enabled: number
  createdAt: string
}

export interface AccountSavePayload {
  name: string
  niche: string
  personaPrompt: string
  ttsProviderId: string
  ttsModel: string
  ttsVoice: string
  ttsDesignPrompt: string
  defaultTemplate: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  dailyTarget: number
  timeSlots: string[]
  cooldownHours: number
}

export type BucketType = 'hook' | 'painPoint' | 'demo' | 'detail' | 'cta'

export interface ClipBucketAssetItem {
  id: string
  productId: string
  bucketType: BucketType
  assetType: 'video' | 'image'
  fileName: string
  mediaUrl: string
  thumbUrl: string | null
  durationSec: number
  resolution: string
  sourceType: string
  usedCount: number
  createdAt: string
}

export interface V2TemplateMeta {
  id: 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  name: string
  description: string
  badge: string
}

export interface VideoVariantItem {
  id: string
  trackingCode: string
  productId: string
  accountId: string
  parentWinnerId: string | null
  title: string
  styleTag: string
  templateId: string
  combinationHash: string
  clipIds: string[]
  perturbConfig: {
    speedFactor?: number
    zoomFactor?: number
    brightness?: number
    saturation?: number
    accentColor?: string
    bgmTrackId?: string
    bgmTone?: 'upbeat' | 'warm' | 'minimal'
  }
  scenesDsl: {
    scenes?: Array<{
      role: string
      headline: string
      badgeText: string
      narration: string
      clipId?: string | null
      durationSec?: number
    }>
  }
  publishCaption: string
  publishHashtags: string[]
  renderStatus: 'queued' | 'compiling' | 'rendering' | 'completed' | 'failed'
  progress: number
  currentStep: string
  ffmpegCommand: string
  logs: string[]
  errorMessage: string | null
  durationMs: number
  videoUrl: string | null
  coverUrl: string | null
  qcReport: {
    passed?: boolean
    resolution?: string
    durationSec?: number
    fileSizeKb?: number
    audioSync?: string
    realAssetCount?: number
    harnessStatus?: string
    harnessScore?: number
    repairAttempts?: number
    harnessChecks?: Array<{
      checkId: string
      name: string
      score: number
      weight: number
      passed: boolean
      detail?: string
    }>
  } | null
  harnessStatus?: 'pending' | 'running' | 'passed' | 'repaired' | 'needsAttention'
  harnessScore?: number
  repairAttempts?: number
  harnessTrace?: Array<{
    round: number
    phase: string
    score: number
    passed: boolean
    blockingFailures: string[]
    warningIssues: string[]
    repairActions: string[]
    renderMs: number
    verifyMs: number
    timestamp: string
    checks?: Array<{
      checkId: string
      name: string
      score: number
      weight: number
      passed: boolean
      detail: string
    }>
  }>
  reviewStatus: 'pending' | 'approved' | 'rejected' | 'discarded'
  reviewNote: string
  parentVariantId?: string | null
  versionNumber?: number
  experimentGroupId?: string | null
  experimentLabel?: string
  experimentVariable?: string
  lockedSpec?: Record<string, unknown>
  contentDigest?: string
  isDemo?: number
  createdAt: string
  updatedAt: string
}

export interface ScheduleSlotItem {
  id: string
  accountId: string
  videoVariantId: string
  publishDate: string
  timeSlot: string
  status: 'scheduled' | 'exported' | 'published'
  exportPath: string
  createdAt: string
}

export interface VideoPerformanceItem {
  id: string
  videoVariantId: string
  platform?: string
  accountId?: string
  platformPostId?: string
  recordedDate: string
  impressions: number
  hookRetention3s: number
  completionRate: number
  clicks: number
  orders: number
  gmv: number
  adSpend: number
  spendMissing?: number
  roas?: number | null
  roasReason?: string
  roi: number
  sourceLabel: string
  importBatchId?: string | null
  matchEvidence?: string
  isDemo?: number
  isLegacy?: number
  createdAt: string
}

export interface OpsCockpitOverview {
  pendingReviewCount: number
  approvedReadyCount: number
  todayScheduledCount: number
  todayTargetTotal: number
  shortageAccountCount: number
  winnerVideoCount: number
  activeRenderingCount: number
  accountProgress: Array<{
    accountId: string
    accountName: string
    niche: string
    ttsLabel: string
    todayScheduled: number
    dailyTarget: number
    timeSlots: string[]
    shortage: number
  }>
  topWinners: Array<{
    videoVariantId: string
    trackingCode: string
    title: string
    accountName: string
    coverUrl: string | null
    hookRetention3s: number
    completionRate: number
    orders: number
    gmv: number
    roi: number
  }>
  ffmpegCapabilities: FfmpegCapabilities
}

export interface VideoProviderStatusItem {
  providerId: string
  displayName: string
  region: string
  protocol: string
  supportsImageToVideo: boolean
  defaultBaseUrl: string
  defaultModel: string
  models: Array<{ id: string; name: string; mode: string }>
  keyPlaceholder: string
  docHint: string
  hasApiKey: boolean
  maskedApiKey: string
  configuredBaseUrl: string
  configuredModel: string
  aspectRatio: '9:16' | '16:9' | '1:1'
  durationSec: number
  resolution: '480p' | '720p' | '1080p'
  isActive: boolean
}

export interface VideoHubOverview {
  activeProviderId: string
  activeDisplayName: string
  activeModel: string
  usingVideoModel: boolean
  providers: VideoProviderStatusItem[]
}

export interface AsrProviderStatus {
  ready: boolean
  activeEngine: string
  configuredProviders: Array<{ providerId: string; displayName: string; model: string }>
  localWhisperAvailable: boolean
  hint: string
}

export interface VideoAsrBreakdownResult {
  ok: boolean
  breakdownId: string | null
  productId: string
  fileName: string
  hasAudioTrack: boolean
  audioDurationSec: number
  asrEngineUsed: string
  transcript: string
  storyboardAnalysis: {
    pacingSummary?: string
    recommendedDurationSec?: number
    segments?: Array<{ role: string; label: string; text: string; visualHint: string }>
  }
  splitClipCount: number
  splitClips: Array<{ id: string; bucketType: string; fileName: string; durationSec: number }>
  note: string
}

export interface WinningGeneInsights {
  totalAttributedSamples: number
  recommendedTemplate: string | null
  recommendedVoice: string | null
  bestHookSample: string | null
  promptInjectionSummary: string
  templateRanking: Array<{
    templateId: string
    sampleCount: number
    avgRoi: number
    avgHook3s: number
    avgCompletion: number
    totalGmv: number
  }>
  voiceRanking: Array<{
    voiceLabel: string
    ttsProviderId: string
    ttsVoice: string
    sampleCount: number
    avgRoi: number
    avgHook3s: number
    totalGmv: number
  }>
  accountRanking: Array<{
    accountId: string
    accountName: string
    sampleCount: number
    avgRoi: number
    avgHook3s: number
    totalGmv: number
  }>
  topHooks: Array<{
    videoVariantId: string
    trackingCode: string
    accountName: string
    templateId: string
    hookNarration: string
    hookRetention3s: number
    completionRate: number
    roi: number
    gmv: number
    geneScore: number
  }>
}

export interface BgmTrackItem {
  id: string
  name: string
  category: string
  fileName: string
  mediaUrl: string
  durationSec: number
  fileSizeKb: number
  isDefault: number
  createdAt: string
}

export interface CharacterSwapProviderItem {
  providerId: string
  displayName: string
  region: string
  modes: string[]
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
  isActive: boolean
}

export interface CharacterSwapOverview {
  activeProviderId: string
  activeDisplayName: string
  activeModel: string
  providers: CharacterSwapProviderItem[]
  comfyWorkflowTemplate: Record<string, unknown>
}

export interface SearchProviderItem {
  providerId: string
  displayName: string
  region: string
  defaultBaseUrl: string
  requiresApiKey: boolean
  keyPlaceholder: string
  docHint: string
  hasApiKey: boolean
  maskedApiKey: string
  configuredBaseUrl: string
  isActive: boolean
}

export interface SearchProvidersOverview {
  activeProviderId: string
  activeDisplayName: string
  ready: boolean
  providers: SearchProviderItem[]
}

export interface TrendCandidateItem {
  title: string
  category: string
  estimatedPrice: number
  mentionCount: number
  sellingPoints: string[]
  corePainPoint: string
  hookSample: string
  commissionNote: string
  sourceUrls: string[]
}

export interface TrendDiscoveryRunItem {
  id: string
  category: string
  keyword: string
  priceRange: string
  searchEngineUsed: string
  queriesExecuted: string[]
  sourceCount: number
  sources: Array<{ title: string; url: string; snippet: string; source: string; query: string }>
  candidates: TrendCandidateItem[]
  painPointStats: Array<{ painPoint: string; mentions: number; hookSuggestion: string }>
  titlePatterns: string[]
  summary: string
  createdAt: string
}

// ===================== V3.1 严谨对账、发布确认、离线演示与单变量对照实验类型 =====================

export interface AttributionSummaryMetrics {
  totalRecords: number
  paidRecords: number
  organicRecords: number
  missingSpendRecords: number
  totalGmv: number
  paidGmv: number
  totalAdSpend: number
  aggregateRoas: number | null
  aggregateRoasReason: string
  totalOrders: number
  totalImpressions: number
  avgHook3s: number | null
  demoRecordCount: number
}

export interface ImportRowPreviewItem {
  id: string
  rowNumber: number
  rawValues: Record<string, string>
  recordedDate: string
  matchedVariantId: string | null
  matchMethod: string
  matchReason: string
  candidateVariantIds: string[]
  rowStatus: 'readyNew' | 'readyUpdate' | 'duplicate' | 'manualRequired' | 'invalid'
  parsedMetrics: {
    impressions?: number
    hookRetention3s?: number
    completionRate?: number
    clicks?: number
    orders?: number
    gmv?: number
    adSpend?: number
    spendMissing?: boolean
    roas?: number | null
    roasReason?: string
  }
  diffSummary: Record<string, { before: number; after: number; delta?: number }>
  errorDetail: string
}

export interface ImportBatchPreviewResult {
  batchId: string
  status: string
  platform: string
  accountId: string
  sourceLabel: string
  isDemo: boolean
  totalRows: number
  newCount: number
  updateCount: number
  duplicateCount: number
  manualCount: number
  invalidCount: number
  summary: Record<string, unknown>
  rows: ImportRowPreviewItem[]
}

export interface ImportBatchCommitResult {
  batchId: string
  status: string
  alreadyCommitted: boolean
  insertedCount: number
  updatedCount: number
  skippedCount: number
  conflictBlockedCount: number
  invalidBlockedCount: number
  records: VideoPerformanceItem[]
}

export interface ImportBatchUndoResult {
  batchId: string
  status: string
  deletedCount: number
  restoredCount: number
  conflictRows: Array<{ rowNumber: number; performanceId: string; reason: string }>
}

export interface ImportBatchSummaryItem {
  id: string
  platform: string
  accountId: string
  sourceLabel: string
  status: 'previewed' | 'committed' | 'undone'
  totalRows: number
  newCount: number
  updateCount: number
  duplicateCount: number
  manualCount: number
  invalidCount: number
  summaryJson: Record<string, unknown>
  isDemo: number
  createdAt: string
  committedAt: string | null
  undoneAt: string | null
}

export interface PublicationRecordItem {
  id: string
  videoVariantId: string
  accountId: string
  platform: string
  remotePostId: string
  status: string
  publishedAt: string
  receiptNote: string
  isDemo: number
  createdAt: string
}

export interface DemoStartResult {
  demoProductId: string
  demoProductTitle: string
  demoAccountId: string
  demoAccountName: string
  clipIds: string[]
  hookClipIds: string[]
  sampleCsvText: string
  licenseNotice: string
  isDemo: boolean
}

export interface ExperimentPreviewResult {
  productId: string
  productTitle: string
  accountId: string
  accountName: string
  variableType: string
  plannedVariantCount: number
  seed: number
  estimatedCostCny: number
  costBasis: string
  missingHints: string[]
  lockedSpec: {
    variableDescription?: string
    seed?: number
    templateId?: string
    voiceProvider?: string
    lockedTailClipIds?: Array<string | null>
    lockedNarrations?: string[]
  }
  variantsPlan: Array<{
    arm: string
    label: string
    hookClipId: string
    hookClipName: string
    hookThumbUrl: string | null
    changedSceneIndex: number
    lockedScenesCount: number
  }>
  canProceed: boolean
}

export interface ExperimentGroupItem {
  id: string
  name: string
  productId: string
  accountId: string
  variableType: string
  seed: number
  lockedSpec: Record<string, unknown>
  isDemo: number
  variants: VideoVariantItem[]
  createdAt: string
}

export interface ExperimentReportResult {
  experimentId: string
  name: string
  variableType: string
  windowLabel: string
  isDemo: boolean
  caveats: string[]
  autoRecommendationEnabled: boolean
  variants: Array<{
    videoVariantId: string
    trackingCode: string
    experimentLabel: string
    versionNumber: number
    parentVariantId: string | null
    reviewStatus: string
    contentDigest: string
    videoUrl: string | null
    coverUrl: string | null
    dayCount: number
    impressions: number
    hookRetention3s: number | null
    orders: number
    gmv: number
    adSpend: number
    roas: number | null
    roasReason: string
    sampleSufficient: boolean
  }>
}
