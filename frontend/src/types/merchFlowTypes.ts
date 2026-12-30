/** MerchFlow 前后端共享类型定义 */

export interface ScoringWeights {
  commissionWeight: number
  ratingWeight: number
  returnPenaltyWeight: number
  supplyWeight: number
}

export interface ProductItem {
  id: string
  title: string
  category: string
  price: number
  commissionRate: number
  shopRating: number
  returnRate: number
  supplyScore: number
  hasViralMaterial: number
  aiScore: number
  sellingPoints: string[]
  status: string
  isDemo?: number
  createdAt: string
}

export interface ProductCreatePayload {
  title: string
  category: string
  price: number
  commissionRate: number
  shopRating: number
  returnRate: number
  supplyScore: number
  hasViralMaterial: boolean
  sellingPoints: string[]
}

export interface BreakdownSegment {
  role: 'hook' | 'painPoint' | 'demo' | 'cta'
  label: string
  text: string
  visualHint: string
}

export interface ReferenceBreakdownItem {
  id: string
  productId: string
  sourceLabel: string
  rawTranscript: string
  storyboardAnalysis: {
    pacingSummary?: string
    recommendedDurationSec?: number
    segments?: BreakdownSegment[]
    videoMeta?: {
      fileName: string
      durationSec: number
      detectedSceneCuts: number[]
      transcriptSource: string
    }
  }
  createdAt: string
}

export interface SceneOverlay {
  badgeText: string
  headline: string
  accentColor: string
  subtitleStyle: 'boldHighlight' | 'cleanBar' | 'priceBanner'
}

export interface SceneItem {
  sceneId: string
  role: 'hook' | 'painPoint' | 'demo' | 'cta'
  durationSec: number
  narration: string
  visualQuery: string
  bgPalette: string[]
  overlay: SceneOverlay
  transitionOut: 'fade' | 'wipeleft' | 'slideup' | 'smoothleft'
}

export interface StoryboardDsl {
  dslVersion: string
  templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  productTitle: string
  priceLabel: string
  resolution: { width: number; height: number; fps: number }
  audio: {
    voiceStyle: string
    speechRate: number
    bgmTone: 'upbeat' | 'warm' | 'minimal'
    bgmDuckingDb: number
  }
  scenes: SceneItem[]
}

export interface ScriptVariantItem {
  id: string
  productId: string
  breakdownId: string | null
  title: string
  styleTag: string
  estimatedDurationSec: number
  scenesDsl: StoryboardDsl
  complianceStatus: string
  complianceFixes: Array<{ original: string; replaced: string }>
  createdAt: string
}

export interface QcReport {
  passed: boolean
  resolution?: string
  durationSec?: number
  videoCodec?: string
  audioCodec?: string
  bitrateKbps?: number
  fileSizeKb?: number
  audioSync?: string
  note?: string
}

export interface RenderTaskItem {
  id: string
  productId: string
  scriptId: string
  templateId: string
  status: 'queued' | 'compiling' | 'rendering' | 'completed' | 'failed'
  progress: number
  currentStep: string
  ffmpegCommand: string
  logs: string[]
  errorMessage: string | null
  durationMs: number
  videoUrl: string | null
  coverUrl: string | null
  qcReport: QcReport | null
  createdAt: string
  updatedAt: string
}

export interface RenderTemplateMeta {
  id: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  name: string
  description: string
  badge: string
}

export interface VoiceOptionMeta {
  id: string
  label: string
  style: string
}

export interface MediaAssetItem {
  id: string
  productId: string
  fileName: string
  assetType: 'video' | 'image'
  mediaUrl: string
  thumbUrl: string | null
  durationSec: number
  resolution: string
  fileSizeKb: number
  createdAt: string
}

export interface StrategyRuleItem {
  id: string
  name: string
  ruleType: 'stopLoss' | 'scaleUp' | 'budgetCap'
  enabled: number
  minSpend: number
  roiThreshold: number
  minOrders: number
  budgetAdjustPercent: number
  description: string
  createdAt: string
}

export interface StrategyDailyPoint {
  day: number
  baselineSpend: number
  baselineGmv: number
  baselineRoi: number
  strategySpend: number
  strategyGmv: number
  strategyRoi: number
}

export interface CreativeAllocationItem {
  creativeId: string
  styleTag: string
  templateId: string
  baselineSpend: number
  strategySpend: number
  strategyRoi: number
  orders: number
  status: 'active' | 'scaled' | 'paused'
}

export interface StrategySimulateResult {
  summary: {
    days: number
    dailyBudget: number
    baselineGmv: number
    strategyGmv: number
    gmvLift: number
    baselineRoi: number
    strategyRoi: number
    roiLiftPercent: number
    stoppedCreatives: number
  }
  dailySeries: StrategyDailyPoint[]
  creativeBreakdown: CreativeAllocationItem[]
  auditLogs: string[]
  feedbackInsights: string[]
}

export interface LlmProviderStatusItem {
  providerId: string
  displayName: string
  region: string
  protocol: string
  defaultBaseUrl: string
  defaultModel: string
  models: string[]
  keyPlaceholder: string
  docHint: string
  hasApiKey: boolean
  maskedApiKey: string
  configuredModel: string
  configuredBaseUrl: string
  isActive: boolean
}

export interface LlmProvidersOverview {
  activeProviderId: string
  activeDisplayName: string
  activeModel: string
  usingExternalLlm: boolean
  providers: LlmProviderStatusItem[]
}

export interface LlmTestResult {
  ok: boolean
  providerId: string
  model: string
  latencyMs: number
  message: string
}

export interface MimoModelMeta {
  id: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
  name: string
  description: string
}

export interface TtsConfigOverview {
  providerId: string
  hasApiKey: boolean
  maskedApiKey: string
  apiBase: string
  model: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
  voice: string
  voiceDesignPrompt: string
  voiceCloneSampleName: string
  hasVoiceCloneSample: boolean
  optimizeTextPreview: boolean
  audioFormat: 'wav' | 'mp3'
  mimoModels: MimoModelMeta[]
  mimoVoices: VoiceOptionMeta[]
  edgeVoices: VoiceOptionMeta[]
}

export interface TtsPreviewResult {
  ok: boolean
  providerUsed: string
  modelUsed: string
  voiceLabel: string
  audioUrl: string | null
  durationSec: number
  latencyMs: number
  finalTextPreview: string | null
  message: string
}

export interface FfmpegCapabilities {
  available: boolean
  ffprobeAvailable?: boolean
  version: string
  hardwareEncoders: string[]
  defaultEncoder?: string
  filters: Record<string, boolean>
}

export interface ChannelAdapterMeta {
  name: string
  displayName: string
  description: string
  version: string
}

export interface DistributionJobItem {
  id: string
  renderTaskId: string
  adapterName: string
  accountRef: string
  caption: string
  hashtags: string[]
  scheduledAt: string
  executeAt?: string | null
  idempotencyKey?: string
  retryCount?: number
  maxRetries?: number
  status: string
  externalPostId: string | null
  resultDetail: Record<string, unknown>
  createdAt: string
}

export interface PublishKitResult {
  renderTaskId: string
  productTitle: string
  recommendedTitles: string[]
  recommendedHashtags: string[]
  productAnchorSummary: string
}

export interface WorkflowTemplateItem {
  id: string
  name: string
  description: string
  minAiScore: number
  topProductLimit: number
  scriptCountPerProduct: number
  styles: string[]
  templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  voiceProvider: string
  autoDistributeAdapter: string
  scheduleDelayMinutes: number
  useWinningGene: number
  runCount: number
  createdAt: string
}

export interface WorkflowRunResult {
  workflowId: string
  workflowName: string
  matchedProductIds: string[]
  generatedScriptCount: number
  renderTaskIds: string[]
  scheduledDistributionCount: number
  geneSummaryUsed: string
}

export interface PerformanceRecordItem {
  id: string
  productTitle: string
  styleTag: string
  templateId: string
  hookSample: string
  impressions: number
  clicks: number
  orders: number
  gmv: number
  adSpend: number
  roi: number
  createdAt: string
}

export interface WinningGeneProfile {
  totalRecords: number
  overallRoi: number
  topStyleTag: string
  topTemplateId: string
  styleRanking: Array<{
    styleTag: string
    avgRoi: number
    totalGmv: number
    totalOrders: number
    samples: number
  }>
  winningHooks: string[]
  promptInjectionPreview: string
}

export interface DashboardOverview {
  totalProducts: number
  highPotentialProducts: number
  totalScripts: number
  completedVideos: number
  activeRenderTasks: number
  scheduledDistributions: number
  totalMediaAssets?: number
  avgRenderSeconds: number
  ffmpegCapabilities: FfmpegCapabilities
  recentRenders: RenderTaskItem[]
}
