/** V2 页面 03：单品爆款项目 + 5 槽位分桶镜头库 + 长原片自动切镜拆条 + 矩阵去重批量混剪车间 */

import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Clapperboard,
  Copy,
  Film,
  FlaskConical,
  Lock,
  Mic,
  Music,
  Plus,
  Scissors,
  Sparkles,
  Trash2,
  Upload,
  UserRoundCheck,
} from 'lucide-react'
import { v2Api } from '../api/v2Api'
import type { ProductCreatePayload, ProductItem } from '../types/merchFlowTypes'
import type {
  AccountProfileItem,
  AsrProviderStatus,
  BgmTrackItem,
  BucketType,
  CharacterSwapOverview,
  ClipBucketAssetItem,
  ExperimentGroupItem,
  ExperimentPreviewResult,
  V2TemplateMeta,
  VideoAsrBreakdownResult,
  VideoHubOverview,
  VideoVariantItem,
} from '../types/v2Types'

interface CampaignStudioViewProps {
  products: ProductItem[]
  activeProductId: string
  accounts: AccountProfileItem[]
  clips: ClipBucketAssetItem[]
  bgmTracks: BgmTrackItem[]
  variants: VideoVariantItem[]
  templates: V2TemplateMeta[]
  buckets: Array<{ id: BucketType; label: string }>
  videoOverview: VideoHubOverview | undefined
  swapOverview: CharacterSwapOverview | undefined
  asrStatus: AsrProviderStatus | undefined
  asrBreakdownResult: VideoAsrBreakdownResult | null
  uploadingClip: boolean
  uploadingBgm: boolean
  splittingVideo: boolean
  breakingDownVideo: boolean
  generatingAiClip: boolean
  generatingSwap: boolean
  savingSwapConfig: boolean
  generatingMatrix: boolean
  enableCharacterSwap?: boolean
  onUploadBgm: (file: File) => void
  onDeleteBgm: (trackId: string) => void
  onSaveSwapConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    model?: string
    activate?: boolean
  }) => void
  onGenerateSwapClip: (payload: {
    productId: string
    accountId: string
    bucketType: BucketType
    mode: 'lipSync' | 'characterSwap'
    sourceClipId?: string | null
    narration?: string
    prompt?: string
    providerId?: string
  }) => void
  onCopySuccess?: (msg: string) => void
  onOpenVideoModelHub: () => void
  onGenerateAiVideoClip: (payload: {
    productId: string
    bucketType: BucketType
    prompt: string
    referenceClipId?: string | null
  }) => void
  onBreakdownReferenceVideo: (
    productId: string,
    file: File,
    fallbackTranscript: string,
    alsoSplitToBuckets: boolean,
  ) => void
  onSelectProduct: (productId: string) => void
  onImportProductCsv: (file: File) => void
  onCreateProduct: (payload: ProductCreatePayload) => void
  onUploadClip: (productId: string, bucketType: BucketType, file: File) => void
  onAutoSplitLongVideo: (productId: string, file: File) => void
  onMoveClipBucket: (clipId: string, bucketType: BucketType) => void
  onDeleteClip: (clipId: string) => void
  onBatchGenerateMatrix: (payload: {
    productId: string
    accountIds: string[]
    countPerAccount: number
    templateOverride: 'accountDefault' | 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
    bgmTone: 'upbeat' | 'warm' | 'minimal'
    bgmTrackId?: string
    enableAntiDupPerturb: boolean
    fastPreview: boolean
  }) => void
  onExperimentCreated?: (group: ExperimentGroupItem) => void
  onGoReview: () => void
}

export function CampaignStudioView({
  products,
  activeProductId,
  accounts,
  clips,
  bgmTracks,
  variants,
  templates,
  buckets,
  videoOverview,
  swapOverview,
  asrStatus,
  asrBreakdownResult,
  uploadingClip,
  uploadingBgm,
  splittingVideo,
  breakingDownVideo,
  generatingAiClip,
  generatingSwap,
  savingSwapConfig,
  generatingMatrix,
  enableCharacterSwap = true,
  onUploadBgm,
  onDeleteBgm,
  onSaveSwapConfig,
  onGenerateSwapClip,
  onCopySuccess,
  onOpenVideoModelHub,
  onGenerateAiVideoClip,
  onBreakdownReferenceVideo,
  onSelectProduct,
  onImportProductCsv,
  onCreateProduct,
  onUploadClip,
  onAutoSplitLongVideo,
  onMoveClipBucket,
  onDeleteClip,
  onBatchGenerateMatrix,
  onExperimentCreated,
  onGoReview,
}: CampaignStudioViewProps) {
  const csvInputRef = useRef<HTMLInputElement>(null)
  const splitInputRef = useRef<HTMLInputElement>(null)
  const asrVideoInputRef = useRef<HTMLInputElement>(null)
  const bucketInputRef = useRef<HTMLInputElement>(null)
  const bgmInputRef = useRef<HTMLInputElement>(null)

  const [uploadTargetBucket, setUploadTargetBucket] = useState<BucketType>('hook')
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([])
  const [countPerAccount, setCountPerAccount] = useState(2)
  const [templateOverride, setTemplateOverride] = useState<
    'accountDefault' | 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  >('accountDefault')
  const [bgmTone, setBgmTone] = useState<'upbeat' | 'warm' | 'minimal'>('upbeat')
  const [bgmTrackId, setBgmTrackId] = useState<string>('auto')
  const [antiDup, setAntiDup] = useState(true)
  const [fastPreview, setFastPreview] = useState(true)
  const [showAddProduct, setShowAddProduct] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [newPrice, setNewPrice] = useState('29.9')
  const [newComm, setNewComm] = useState('35')
  const [showAiVideoBar, setShowAiVideoBar] = useState(false)
  const [showAsrBar, setShowAsrBar] = useState(false)
  const [showSwapBar, setShowSwapBar] = useState(false)
  const [swapAccountId, setSwapAccountId] = useState('')
  const [swapMode, setSwapMode] = useState<'lipSync' | 'characterSwap'>('lipSync')
  const [swapBucket, setSwapBucket] = useState<BucketType>('hook')
  const [swapSourceClipId, setSwapSourceClipId] = useState('')
  const [swapNarration, setSwapNarration] = useState('')
  const [swapProviderId, setSwapProviderId] = useState('localAvatarAnchor')
  const [swapApiKey, setSwapApiKey] = useState('')
  const [swapApiBase, setSwapApiBase] = useState('')
  const [asrFallbackText, setAsrFallbackText] = useState('')
  const [asrAlsoSplit, setAsrAlsoSplit] = useState(true)
  const [aiClipBucket, setAiClipBucket] = useState<BucketType>('hook')
  const [aiClipPrompt, setAiClipPrompt] = useState('')
  const [aiRefImageClipId, setAiRefImageClipId] = useState('')

  // V3.1 D8：单变量对照实验（只换前 3 秒 A/B/C）
  const [expAccountId, setExpAccountId] = useState('')
  const [expName, setExpName] = useState('前3秒开场对照实验')
  const [expVoiceMode, setExpVoiceMode] = useState<'offlineSynth' | 'auto'>('offlineSynth')
  const [expSeed, setExpSeed] = useState(2026)
  const [expPreview, setExpPreview] = useState<ExperimentPreviewResult | null>(null)
  const [expLoadingPreview, setExpLoadingPreview] = useState(false)
  const [expCreating, setExpCreating] = useState(false)
  const [expError, setExpError] = useState<string | null>(null)

  const activeProduct = products.find((p) => p.id === activeProductId) ?? products[0]
  const enabledAccounts = accounts.filter((a) => a.enabled === 1)

  useEffect(() => {
    if (selectedAccountIds.length === 0 && enabledAccounts.length > 0) {
      setSelectedAccountIds(enabledAccounts.slice(0, 2).map((a) => a.id))
    }
    if (!swapAccountId && accounts.length > 0) {
      const withAvatar = accounts.find((a) => Boolean(a.avatarUrl))
      setSwapAccountId((withAvatar ?? accounts[0]).id)
    }
  }, [accounts])

  useEffect(() => {
    if (!activeProduct || accounts.length === 0) return
    const matchingAcc =
      activeProduct.isDemo === 1
        ? accounts.find((a) => a.isDemo === 1) ?? accounts[0]
        : accounts.find((a) => (a.isDemo ?? 0) === 0) ?? accounts[0]
    if (matchingAcc) {
      setExpAccountId(matchingAcc.id)
    }
    setExpPreview(null)
    setExpError(null)
  }, [activeProduct?.id, accounts.length])

  const handlePreviewExperiment = async () => {
    if (!activeProduct || !expAccountId) return
    setExpLoadingPreview(true)
    setExpError(null)
    try {
      const res = await v2Api.previewExperiment({
        productId: activeProduct.id,
        accountId: expAccountId,
        name: expName,
        templateId: templateOverride === 'accountDefault' ? 'hookTopBarV2' : templateOverride,
        bgmTone,
        bgmTrackId: bgmTrackId === 'auto' || bgmTrackId.startsWith('synth') ? 'none' : bgmTrackId,
        voiceProvider: expVoiceMode,
        seed: expSeed,
        fastPreview,
      })
      setExpPreview(res)
    } catch (err) {
      setExpError(err instanceof Error ? err.message : '实验预览失败')
    } finally {
      setExpLoadingPreview(false)
    }
  }

  const handleCreateExperiment = async () => {
    if (!activeProduct || !expAccountId) return
    setExpCreating(true)
    setExpError(null)
    try {
      const group = await v2Api.createExperiment({
        productId: activeProduct.id,
        accountId: expAccountId,
        name: expName,
        templateId: templateOverride === 'accountDefault' ? 'hookTopBarV2' : templateOverride,
        bgmTone,
        bgmTrackId: bgmTrackId === 'auto' || bgmTrackId.startsWith('synth') ? 'none' : bgmTrackId,
        voiceProvider: expVoiceMode,
        seed: expSeed,
        budgetCapCny: 5.0,
        fastPreview,
      })
      onExperimentCreated?.(group)
    } catch (err) {
      setExpError(err instanceof Error ? err.message : '实验生成失败')
    } finally {
      setExpCreating(false)
    }
  }

  useEffect(() => {
    if (swapOverview?.activeProviderId) {
      setSwapProviderId(swapOverview.activeProviderId)
    }
  }, [swapOverview?.activeProviderId])

  const bucketList: Array<{ id: BucketType; label: string }> =
    buckets.length > 0
      ? buckets
      : [
          { id: 'hook', label: '01 黄金3秒开场' },
          { id: 'painPoint', label: '02 痛点场景' },
          { id: 'demo', label: '03 核心实测' },
          { id: 'detail', label: '04 细节特写' },
          { id: 'cta', label: '05 转化收尾' },
        ]

  // 计算 5 桶理论不重复组合数
  const comboCapacity = bucketList.reduce((acc, b) => {
    const cnt = clips.filter((c) => c.bucketType === b.id).length
    return acc * Math.max(cnt, 1)
  }, 1)

  const toggleAccount = (id: string) => {
    setSelectedAccountIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    )
  }

  const productVariants = variants.filter((v) => v.productId === activeProductId)

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
      {/* 左侧栏：单品爆款项目列表 */}
      <aside className="space-y-3 rounded-2xl border border-[#e4e4df] bg-white p-4 lg:col-span-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-bold text-[#141413]">单品项目池 ({products.length})</h2>
          <div className="flex gap-1">
            <input
              ref={csvInputRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) {
                  onImportProductCsv(f)
                  e.target.value = ''
                }
              }}
            />
            <button
              type="button"
              onClick={() => csvInputRef.current?.click()}
              title="导入团长/选品 CSV 表"
              className="rounded-lg border border-[#e4e4df] p-1.5 text-[#62625d] hover:bg-[#efefeb]"
            >
              <Upload className="h-3.5 w-3.5" />
            </button>
            <button
              type="button"
              onClick={() => setShowAddProduct((v) => !v)}
              title="快速新建单品项目"
              className="rounded-lg bg-[#141413] p-1.5 text-white hover:bg-[#2d2d2b]"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {showAddProduct && (
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (!newTitle.trim()) return
              onCreateProduct({
                title: newTitle.trim(),
                category: '居家百货',
                price: Number(newPrice) || 29.9,
                commissionRate: Number(newComm) || 30,
                shopRating: 4.88,
                returnRate: 4.0,
                supplyScore: 90,
                hasViralMaterial: true,
                sellingPoints: ['高性价比爆款', '实测省心好用'],
              })
              setNewTitle('')
              setShowAddProduct(false)
            }}
            className="space-y-2 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-2.5 text-xs"
          >
            <input
              type="text"
              required
              minLength={2}
              placeholder="商品名称"
              value={newTitle}
              onChange={(e) => setNewTitle(e.target.value)}
              className="merchFieldInput text-xs"
            />
            <div className="grid grid-cols-2 gap-1.5">
              <input
                type="number"
                step="0.1"
                value={newPrice}
                onChange={(e) => setNewPrice(e.target.value)}
                placeholder="售价"
                className="merchFieldInput numTabular text-xs"
              />
              <input
                type="number"
                step="1"
                value={newComm}
                onChange={(e) => setNewComm(e.target.value)}
                placeholder="佣金%"
                className="merchFieldInput numTabular text-xs"
              />
            </div>
            <button
              type="submit"
              className="w-full rounded-lg bg-[#ea580c] py-1.5 text-xs font-semibold text-white"
            >
              创建单品项目
            </button>
          </form>
        )}

        <div className="max-h-[620px] space-y-2 overflow-y-auto pr-0.5">
          {products.map((p) => {
            const active = p.id === activeProduct?.id
            return (
              <button
                key={p.id}
                type="button"
                onClick={() => onSelectProduct(p.id)}
                className={`w-full rounded-xl border p-3 text-left transition ${
                  active
                    ? 'border-[#ea580c] bg-[#fff4ed] ring-1 ring-[#ea580c]/20'
                    : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                }`}
              >
                <div className="line-clamp-2 text-xs font-semibold text-[#141413]">{p.title}</div>
                <div className="numTabular mt-1.5 flex items-center justify-between text-[11px]">
                  <span className="font-bold text-[#ea580c]">
                    ¥{p.price.toFixed(1)} · 佣{p.commissionRate}%
                  </span>
                  <span className="rounded bg-white px-1.5 py-0.5 font-semibold text-[#15803d] border border-[#e4e4df]">
                    {p.aiScore}分
                  </span>
                </div>
              </button>
            )
          })}
        </div>
      </aside>

      {/* 右侧主区：当前单品 5 桶镜头库 + 矩阵去重混剪 */}
      <div className="space-y-5 lg:col-span-9">
        {activeProduct && (
          <>
            {/* 区域一：5 槽位实拍分桶镜头库 */}
            <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-bold text-[#141413]">{activeProduct.title}</h2>
                    <span className="numTabular rounded-full bg-[#fff4ed] px-2.5 py-0.5 text-xs font-semibold text-[#c2410c]">
                      ¥{activeProduct.price.toFixed(1)} · 佣金 {activeProduct.commissionRate}%
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#62625d]">
                    按 5 个带货镜头职能分桶管理实拍素材（已入库 <strong className="numTabular text-[#141413]">{clips.length}</strong> 段 · 理论可生成 <strong className="numTabular text-[#ea580c]">{comboCapacity}</strong> 种不重复镜头组合）
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      if (!videoOverview?.usingVideoModel) {
                        onOpenVideoModelHub()
                        return
                      }
                      if (!aiClipPrompt && activeProduct) {
                        setAiClipPrompt(
                          `竖屏电商带货特写镜头：自然柔光下展示${activeProduct.title}，镜头缓慢推进突出细节质感，真实手机实拍风格`,
                        )
                      }
                      setShowAiVideoBar((v) => !v)
                    }}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#ea580c] bg-[#fff4ed] px-3.5 py-2 text-xs font-semibold text-[#c2410c] hover:bg-[#ffedd5]"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    {videoOverview?.usingVideoModel
                      ? `AI 生成视频入桶 (${videoOverview.activeDisplayName.split('（')[0]})`
                      : '配置视频大模型生成镜头'}
                  </button>

                  {enableCharacterSwap && (
                    <button
                      type="button"
                      onClick={() => setShowSwapBar((v) => !v)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-2 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
                    >
                      <UserRoundCheck className="h-3.5 w-3.5 text-[#ea580c]" />
                      视频换人 / 主播复刻
                    </button>
                  )}

                  <button
                    type="button"
                    onClick={() => setShowAsrBar((v) => !v)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3.5 py-2 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
                  >
                    <Mic className="h-3.5 w-3.5 text-[#ea580c]" />
                    爆款原片 ASR 语音拆解
                  </button>

                  <input
                    ref={splitInputRef}
                    type="file"
                    accept="video/mp4,video/quicktime,video/webm"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0]
                      if (f) {
                        onAutoSplitLongVideo(activeProduct.id, f)
                        e.target.value = ''
                      }
                    }}
                  />
                  <button
                    type="button"
                    disabled={splittingVideo}
                    onClick={() => splitInputRef.current?.click()}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#141413] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                  >
                    <Scissors className="h-3.5 w-3.5 text-[#fb923c]" />
                    {splittingVideo ? 'FFmpeg 正在自动切镜...' : '上传长实拍原片 → 自动切镜入桶'}
                  </button>
                </div>
              </div>

              {/* P2：视频角色替换与账号专属主播对口型复刻工作面板 */}
              {enableCharacterSwap && showSwapBar && (
                <div className="mb-4 space-y-3 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-[#9a3412]">
                        视频角色替换 / 账号专属主播对口型复刻（自动生成镜头入 5 桶）
                      </span>
                      <span className="ml-2 rounded-full bg-white px-2 py-0.5 font-mono text-[10px] text-[#62625d] border border-[#e4e4de]">
                        当前引擎：{swapOverview?.activeDisplayName ?? '本地主播复刻'}
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => {
                        const wf = JSON.stringify(swapOverview?.comfyWorkflowTemplate ?? {}, null, 2)
                        void navigator.clipboard.writeText(wf)
                        onCopySuccess?.('已复制 ComfyUI (SAM 2 锁商品 + Wan2.1-VACE 换人) 工作流 JSON')
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4de] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#141413] hover:bg-[#f5f5f2]"
                    >
                      <Copy className="h-3 w-3 text-[#ea580c]" />
                      复制 ComfyUI 锁商品换人 JSON
                    </button>
                  </div>

                  {/* 引擎选择与免跳转就地配置 */}
                  <div className="grid grid-cols-1 gap-2 rounded-lg border border-[#e4e4de] bg-white p-2.5 sm:grid-cols-12">
                    <select
                      value={swapProviderId}
                      onChange={(e) => {
                        const id = e.target.value
                        setSwapProviderId(id)
                        const p = swapOverview?.providers.find((x) => x.providerId === id)
                        if (p) setSwapApiBase(p.configuredBaseUrl)
                      }}
                      className="merchFieldInput text-xs sm:col-span-4"
                    >
                      {(swapOverview?.providers ?? []).map((p) => (
                        <option key={p.providerId} value={p.providerId}>
                          {p.displayName} {p.hasApiKey ? '✓已配Key' : ''}
                        </option>
                      ))}
                    </select>
                    <input
                      type="password"
                      value={swapApiKey}
                      onChange={(e) => setSwapApiKey(e.target.value)}
                      placeholder={
                        swapOverview?.providers.find((x) => x.providerId === swapProviderId)?.keyPlaceholder ??
                        '填入引擎 API Key（本地引擎/ComfyUI 可留空）'
                      }
                      className="merchFieldInput text-xs sm:col-span-4"
                    />
                    <input
                      type="text"
                      value={swapApiBase}
                      onChange={(e) => setSwapApiBase(e.target.value)}
                      placeholder="可选接口地址（如 http://127.0.0.1:8188）"
                      className="merchFieldInput text-xs sm:col-span-2"
                    />
                    <button
                      type="button"
                      disabled={savingSwapConfig}
                      onClick={() => {
                        onSaveSwapConfig({
                          providerId: swapProviderId,
                          apiKey: swapApiKey,
                          apiBase: swapApiBase || undefined,
                          activate: true,
                        })
                        setSwapApiKey('')
                      }}
                      className="rounded-lg bg-[#141413] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50 sm:col-span-2"
                    >
                      {savingSwapConfig ? '保存中...' : '保存并启用'}
                    </button>
                  </div>

                  {/* 生成复刻镜头参数 */}
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                    <select
                      value={swapAccountId}
                      onChange={(e) => setSwapAccountId(e.target.value)}
                      className="merchFieldInput text-xs sm:col-span-3"
                    >
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          主播：{a.name} {a.avatarUrl ? '✓已传形象图' : '(需先在账号矩阵传图)'}
                        </option>
                      ))}
                    </select>
                    <select
                      value={swapMode}
                      onChange={(e) => setSwapMode(e.target.value as 'lipSync' | 'characterSwap')}
                      className="merchFieldInput text-xs sm:col-span-3"
                    >
                      <option value="lipSync">账号主播图 + 音色对口型复刻</option>
                      <option value="characterSwap">参考视频整段换人物（保商品）</option>
                    </select>
                    <select
                      value={swapSourceClipId}
                      onChange={(e) => setSwapSourceClipId(e.target.value)}
                      className="merchFieldInput text-xs sm:col-span-3"
                    >
                      <option value="">可选：关联参考视频镜头（画中画/换人源）</option>
                      {clips
                        .filter((c) => c.assetType === 'video')
                        .map((v) => (
                          <option key={v.id} value={v.id}>
                            [{v.bucketType}] {v.fileName} ({v.durationSec}s)
                          </option>
                        ))}
                    </select>
                    <select
                      value={swapBucket}
                      onChange={(e) => setSwapBucket(e.target.value as BucketType)}
                      className="merchFieldInput text-xs sm:col-span-3"
                    >
                      {bucketList.map((b) => (
                        <option key={b.id} value={b.id}>
                          入桶：{b.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                    <input
                      type="text"
                      value={swapNarration}
                      onChange={(e) => setSwapNarration(e.target.value)}
                      placeholder="可选：输入主播这 3~5 秒的开场/收尾口播台词（留空则按当前商品自动生成）"
                      className="merchFieldInput text-xs sm:col-span-9"
                    />
                    <button
                      type="button"
                      disabled={generatingSwap || !swapAccountId}
                      onClick={() =>
                        onGenerateSwapClip({
                          productId: activeProduct.id,
                          accountId: swapAccountId,
                          bucketType: swapBucket,
                          mode: swapMode,
                          sourceClipId: swapSourceClipId || null,
                          narration: swapNarration,
                          providerId: swapProviderId,
                        })
                      }
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50 sm:col-span-3"
                    >
                      <UserRoundCheck className="h-3.5 w-3.5" />
                      {generatingSwap ? '换人复刻生成中...' : '生成主播复刻镜头入桶'}
                    </button>
                  </div>
                </div>
              )}

              {/* 升级 ③：参考爆款原片一键 ASR 语音转文字 + 4 段结构拆解面板 */}
              {showAsrBar && (
                <div className="mb-4 space-y-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-bold text-[#141413]">
                        参考爆款原片一键 ASR 转写与 4 段结构拆解
                      </span>
                      <span className="ml-2 rounded-full border border-[#e4e4df] bg-white px-2 py-0.5 font-mono text-[10px] text-[#62625d]">
                        引擎：{asrStatus?.activeEngine ?? '检测中'}
                      </span>
                    </div>
                    <label className="inline-flex cursor-pointer items-center gap-1.5 text-[11px] text-[#141413]">
                      <input
                        type="checkbox"
                        checked={asrAlsoSplit}
                        onChange={(e) => setAsrAlsoSplit(e.target.checked)}
                        className="accent-[#ea580c]"
                      />
                      同步自动切镜入 5 桶
                    </label>
                  </div>

                  <p className="text-[11px] text-[#62625d]">{asrStatus?.hint}</p>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-12">
                    <input
                      type="text"
                      value={asrFallbackText}
                      onChange={(e) => setAsrFallbackText(e.target.value)}
                      placeholder="可选：未配 ASR Key 时可粘贴参考口播，上传视频将同时切镜+拆解 4 段结构"
                      className="merchFieldInput text-xs sm:col-span-9"
                    />
                    <input
                      ref={asrVideoInputRef}
                      type="file"
                      accept="video/mp4,video/quicktime,video/webm,audio/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0]
                        if (f && activeProduct) {
                          onBreakdownReferenceVideo(activeProduct.id, f, asrFallbackText, asrAlsoSplit)
                          e.target.value = ''
                        }
                      }}
                    />
                    <button
                      type="button"
                      disabled={breakingDownVideo}
                      onClick={() => asrVideoInputRef.current?.click()}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#ea580c] px-3 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50 sm:col-span-3"
                    >
                      <Mic className="h-3.5 w-3.5" />
                      {breakingDownVideo ? '抽音拆解中...' : '上传爆款视频拆解'}
                    </button>
                  </div>

                  {asrBreakdownResult && asrBreakdownResult.productId === activeProduct.id && (
                    <div className="space-y-2 rounded-xl border border-[#e4e4df] bg-white p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span className="font-semibold text-[#15803d]">
                          {asrBreakdownResult.fileName} · 音频 {asrBreakdownResult.audioDurationSec}s · 引擎{' '}
                          {asrBreakdownResult.asrEngineUsed}
                          {asrBreakdownResult.splitClipCount > 0 && ` · 已拆入 ${asrBreakdownResult.splitClipCount} 段镜头`}
                        </span>
                      </div>
                      {asrBreakdownResult.note && (
                        <p className="text-[11px] text-[#c2410c]">{asrBreakdownResult.note}</p>
                      )}
                      {asrBreakdownResult.transcript && (
                        <div className="rounded-lg bg-[#fafaf8] p-2 text-[11px] leading-relaxed text-[#141413]">
                          <strong>提取逐字稿：</strong>
                          {asrBreakdownResult.transcript}
                        </div>
                      )}
                      {asrBreakdownResult.storyboardAnalysis?.segments && (
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {asrBreakdownResult.storyboardAnalysis.segments.map((seg, i) => (
                            <div key={i} className="rounded-lg border border-[#e4e4df] p-2 text-[11px]">
                              <div className="font-semibold text-[#ea580c]">{seg.label}</div>
                              <div className="mt-0.5 text-[#141413]">{seg.text}</div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {/* AI 视频大模型生成镜头直接入桶操作条 */}
              {showAiVideoBar && videoOverview?.usingVideoModel && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault()
                    if (!aiClipPrompt.trim()) return
                    onGenerateAiVideoClip({
                      productId: activeProduct.id,
                      bucketType: aiClipBucket,
                      prompt: aiClipPrompt.trim(),
                      referenceClipId: aiRefImageClipId || null,
                    })
                  }}
                  className="mb-4 space-y-2.5 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3.5 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[#9a3412]">
                      当前视频模型：{videoOverview.activeDisplayName} · {videoOverview.activeModel}
                    </span>
                    <button
                      type="button"
                      onClick={onOpenVideoModelHub}
                      className="text-[11px] font-medium text-[#ea580c] underline"
                    >
                      切换视频厂商
                    </button>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
                    <select
                      value={aiClipBucket}
                      onChange={(e) => setAiClipBucket(e.target.value as BucketType)}
                      className="merchFieldInput text-xs"
                    >
                      {bucketList.map((b) => (
                        <option key={b.id} value={b.id}>
                          生成入：{b.label}
                        </option>
                      ))}
                    </select>
                    <select
                      value={aiRefImageClipId}
                      onChange={(e) => setAiRefImageClipId(e.target.value)}
                      className="merchFieldInput text-xs sm:col-span-2"
                    >
                      <option value="">纯文生视频（T2V）</option>
                      {clips
                        .filter((c) => c.assetType === 'image')
                        .map((img) => (
                          <option key={img.id} value={img.id}>
                            图生视频 (I2V)：基于 {img.fileName}
                          </option>
                        ))}
                    </select>
                    <button
                      type="submit"
                      disabled={generatingAiClip || aiClipPrompt.trim().length < 4}
                      className="rounded-lg bg-[#ea580c] px-4 py-2 font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                    >
                      {generatingAiClip ? 'AI 视频生成中...' : '生成并自动入桶'}
                    </button>
                  </div>
                  <input
                    type="text"
                    required
                    minLength={4}
                    value={aiClipPrompt}
                    onChange={(e) => setAiClipPrompt(e.target.value)}
                    placeholder="描述你想要的 9:16 实拍感带货镜头画面..."
                    className="merchFieldInput text-xs"
                  />
                </form>
              )}

              <input
                ref={bucketInputRef}
                type="file"
                accept="video/mp4,video/quicktime,video/webm,image/jpeg,image/png,image/webp"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) {
                    onUploadClip(activeProduct.id, uploadTargetBucket, f)
                    e.target.value = ''
                  }
                }}
              />

              {/* 5 槽位横向分桶卡片 */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-5">
                {bucketList.map((bucket) => {
                  const bucketClips = clips.filter((c) => c.bucketType === bucket.id)
                  return (
                    <div
                      key={bucket.id}
                      className="flex flex-col rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2.5"
                    >
                      <div className="mb-2 flex items-center justify-between">
                        <span className="text-[11px] font-bold text-[#141413]">{bucket.label}</span>
                        <span className="numTabular rounded bg-white px-1.5 py-0.5 text-[10px] font-semibold text-[#62625d] border border-[#e4e4df]">
                          {bucketClips.length}
                        </span>
                      </div>

                      <div className="min-h-[110px] flex-1 space-y-1.5">
                        {bucketClips.map((clip) => (
                          <div
                            key={clip.id}
                            className="rounded-lg border border-[#e4e4df] bg-white p-1.5 text-[11px]"
                          >
                            <div className="flex items-center gap-1.5">
                              {clip.thumbUrl ? (
                                <img
                                  src={clip.thumbUrl}
                                  alt={clip.fileName}
                                  className="h-10 w-8 shrink-0 rounded object-cover"
                                />
                              ) : (
                                <div className="h-10 w-8 shrink-0 rounded bg-[#efefeb]" />
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="truncate font-medium text-[#141413]">
                                  {clip.fileName}
                                </div>
                                <div className="numTabular text-[10px] text-[#62625d]">
                                  {clip.durationSec}s · 复用{clip.usedCount}次
                                </div>
                              </div>
                            </div>
                            <div className="mt-1.5 flex items-center justify-between gap-1">
                              <select
                                aria-label="调整分桶"
                                value={clip.bucketType}
                                onChange={(e) =>
                                  onMoveClipBucket(clip.id, e.target.value as BucketType)
                                }
                                className="w-full rounded border border-[#e4e4df] bg-[#fafaf8] px-1 py-0.5 text-[10px]"
                              >
                                {bucketList.map((b) => (
                                  <option key={b.id} value={b.id}>
                                    → {b.label}
                                  </option>
                                ))}
                              </select>
                              <button
                                type="button"
                                aria-label="删除镜头"
                                onClick={() => onDeleteClip(clip.id)}
                                className="rounded p-0.5 text-[#a1a1aa] hover:text-[#b91c1c]"
                              >
                                <Trash2 className="h-3 w-3" />
                              </button>
                            </div>
                          </div>
                        ))}
                      </div>

                      <button
                        type="button"
                        disabled={uploadingClip}
                        onClick={() => {
                          setUploadTargetBucket(bucket.id)
                          bucketInputRef.current?.click()
                        }}
                        className="mt-2 inline-flex w-full items-center justify-center gap-1 rounded-lg border border-dashed border-[#d4d4d8] bg-white py-1.5 text-[11px] font-medium text-[#62625d] hover:border-[#ea580c] hover:text-[#ea580c]"
                      >
                        <Plus className="h-3 w-3" />
                        传视频/图入桶
                      </button>
                    </div>
                  )
                })}
              </div>
            </section>

            {/* V3.1 D8 区域：单变量对照实验（只换前 3 秒 A/B/C） */}
            <section className="rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <FlaskConical className="h-4 w-4 text-[#ea580c]" />
                  <h3 className="text-sm font-bold text-[#141413]">
                    单变量对照实验：只换前 3 秒开头（A / B / C）
                  </h3>
                  <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#fb923c]">
                    V3.1 锁参对照
                  </span>
                </div>
                <span className="inline-flex items-center gap-1 text-[11px] text-[#9a3412]">
                  <Lock className="h-3 w-3" />
                  锁定后 3 幕镜头、全部台词、BGM 与种子，每版分配独立短码
                </span>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#62625d]">实验名称</span>
                  <input
                    type="text"
                    value={expName}
                    onChange={(e) => setExpName(e.target.value)}
                    className="merchFieldInput bg-white text-xs"
                  />
                </label>
                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#62625d]">发布账号</span>
                  <select
                    value={expAccountId}
                    onChange={(e) => setExpAccountId(e.target.value)}
                    className="merchFieldInput bg-white text-xs"
                  >
                    {accounts.map((a) => (
                      <option key={a.id} value={a.id}>
                        {a.name}
                        {a.isDemo === 1 ? '（演示隔离）' : ''}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#62625d]">配音引擎与费用</span>
                  <select
                    value={expVoiceMode}
                    onChange={(e) => setExpVoiceMode(e.target.value as 'offlineSynth' | 'auto')}
                    className="merchFieldInput bg-white text-xs"
                  >
                    <option value="offlineSynth">本地离线音轨（¥0.00 · 零外网）</option>
                    <option value="auto">使用已激活云端语音（约 ¥0.03/版）</option>
                  </select>
                </label>
                <label className="block text-xs">
                  <span className="mb-1 block font-medium text-[#62625d]">固定随机种子</span>
                  <input
                    type="number"
                    min={1}
                    max={999999}
                    value={expSeed}
                    onChange={(e) => setExpSeed(Number(e.target.value) || 2026)}
                    className="merchFieldInput numTabular bg-white text-xs"
                  />
                </label>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  disabled={expLoadingPreview || !expAccountId}
                  onClick={() => void handlePreviewExperiment()}
                  className="inline-flex items-center gap-1.5 rounded-xl border border-[#ea580c] bg-white px-4 py-2 text-xs font-semibold text-[#c2410c] hover:bg-[#fff4ed] disabled:opacity-50"
                >
                  {expLoadingPreview ? '正在校验锁定项...' : '1. 预览对照计划与预计费用'}
                </button>
                <button
                  type="button"
                  disabled={expCreating || !expAccountId || (expPreview !== null && !expPreview.canProceed)}
                  onClick={() => void handleCreateExperiment()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {expCreating
                    ? '正在渲染锁参对照 A/B/C...'
                    : `2. 生成 ${expPreview ? expPreview.plannedVariantCount : '最多 3'} 版对照并去并排审片`}
                </button>
              </div>

              {expError && (
                <div className="mt-3 rounded-xl border border-[#fecaca] bg-[#fef2f2] px-3 py-2 text-xs text-[#b91c1c]">
                  {expError}
                </div>
              )}

              {expPreview && (
                <div className="mt-3 space-y-2.5 rounded-xl border border-[#e4e4de] bg-white p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="font-semibold text-[#141413]">
                      计划产出 <span className="numTabular text-[#ea580c]">{expPreview.plannedVariantCount}</span> 版对照
                      （Seed #{expPreview.seed}）
                    </div>
                    <span className="numTabular rounded-full bg-[#dcfce7] px-2.5 py-0.5 text-[11px] font-semibold text-[#15803d]">
                      预计费用 ¥{expPreview.estimatedCostCny.toFixed(2)} · {expPreview.costBasis}
                    </span>
                  </div>
                  <p className="text-[11px] text-[#62625d]">{expPreview.lockedSpec.variableDescription}</p>
                  {expPreview.missingHints.length > 0 && (
                    <div className="rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[11px] text-[#92400e]">
                      {expPreview.missingHints.map((h, i) => (
                        <div key={i}>• {h}</div>
                      ))}
                    </div>
                  )}
                  {expPreview.variantsPlan.length > 0 && (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      {expPreview.variantsPlan.map((arm) => (
                        <div
                          key={arm.arm}
                          className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-2 text-[11px]"
                        >
                          <div className="font-bold text-[#141413]">{arm.label}</div>
                          <div className="mt-0.5 text-[#62625d]">
                            第 1 幕替换：{arm.hookClipName} · 后 {arm.lockedScenesCount} 幕已锁
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </section>

            {/* 区域二：矩阵去重批量混剪控制台 */}
            <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Clapperboard className="h-4 w-4 text-[#ea580c]" />
                  <h3 className="text-sm font-bold text-[#141413]">
                    矩阵去重批量混剪（全屏无遮挡真带货版式 + 按号独立人设/语音）
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={onGoReview}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-[#ea580c] hover:underline"
                >
                  前往高速审片室 ({productVariants.filter((v) => v.reviewStatus === 'pending').length} 待审)
                  <ArrowRight className="h-3.5 w-3.5" />
                </button>
              </div>

              <div className="space-y-4 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-4">
                <div>
                  <div className="mb-1.5 text-xs font-semibold text-[#141413]">
                    1. 勾选目标带货账号（自动沿用每个号专属的人设口吻与绑定的语音模型）
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {enabledAccounts.map((acc) => {
                      const active = selectedAccountIds.includes(acc.id)
                      return (
                        <button
                          key={acc.id}
                          type="button"
                          onClick={() => toggleAccount(acc.id)}
                          className={`rounded-xl border px-3 py-2 text-left text-xs transition ${
                            active
                              ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#c2410c]'
                              : 'border-[#e4e4df] bg-white text-[#62625d]'
                          }`}
                        >
                          <div>{acc.name}</div>
                          <div className="font-mono text-[10px] font-normal opacity-80">
                            {acc.ttsProviderId} · {acc.ttsVoice}
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
                  <label className="block text-xs">
                    <span className="mb-1 block font-medium text-[#62625d]">每号生产条数</span>
                    <input
                      type="number"
                      min={1}
                      max={10}
                      value={countPerAccount}
                      onChange={(e) => setCountPerAccount(Number(e.target.value))}
                      className="merchFieldInput numTabular text-xs"
                    />
                  </label>

                  <label className="block text-xs sm:col-span-2">
                    <span className="mb-1 block font-medium text-[#62625d]">成片无遮挡版式</span>
                    <select
                      value={templateOverride}
                      onChange={(e) =>
                        setTemplateOverride(
                          e.target.value as
                            | 'accountDefault'
                            | 'hookTopBarV2'
                            | 'cleanFullScreenV2'
                            | 'beforeAfterSplitV2',
                        )
                      }
                      className="merchFieldInput text-xs"
                    >
                      <option value="accountDefault">按各账号默认版式自动适配（推荐）</option>
                      {templates.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </label>

                  <div className="block text-xs">
                    <div className="mb-1 flex items-center justify-between">
                      <span className="font-medium text-[#62625d]">真实 BGM 音频曲库</span>
                      <button
                        type="button"
                        disabled={uploadingBgm}
                        onClick={() => bgmInputRef.current?.click()}
                        className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#ea580c] hover:underline disabled:opacity-50"
                      >
                        <Music className="h-3 w-3" />
                        {uploadingBgm ? '上传中...' : '+ 传 MP3/WAV'}
                      </button>
                      <input
                        ref={bgmInputRef}
                        type="file"
                        accept="audio/mpeg,audio/wav,audio/mp4,audio/aac,.mp3,.wav,.m4a,.aac"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0]
                          if (f) {
                            onUploadBgm(f)
                            e.target.value = ''
                          }
                        }}
                      />
                    </div>
                    <select
                      value={bgmTrackId}
                      onChange={(e) => {
                        const val = e.target.value
                        setBgmTrackId(val)
                        if (val === 'synth:warm') setBgmTone('warm')
                        else if (val === 'synth:minimal') setBgmTone('minimal')
                        else setBgmTone('upbeat')
                      }}
                      className="merchFieldInput text-xs"
                    >
                      <option value="auto">
                        {bgmTracks.length > 0
                          ? `自动选用默认真实 BGM（${bgmTracks.find((b) => b.isDefault === 1)?.name ?? bgmTracks[0].name}）`
                          : '自动（暂未传真实 BGM，使用轻快节拍）'}
                      </option>
                      {bgmTracks.map((b) => (
                        <option key={b.id} value={b.id}>
                          🎵 {b.name} ({b.durationSec}s)
                        </option>
                      ))}
                      <option value="synth">内置合成：轻快热卖节拍</option>
                      <option value="synth:warm">内置合成：温暖生活安利</option>
                      <option value="synth:minimal">内置合成：极简测评质感</option>
                    </select>
                  </div>
                </div>

                {bgmTracks.length > 0 && (
                  <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#e4e4de] bg-white px-3 py-2 text-[11px]">
                    <span className="font-semibold text-[#62625d]">曲库 ({bgmTracks.length})：</span>
                    {bgmTracks.slice(0, 4).map((b) => (
                      <span
                        key={b.id}
                        className="inline-flex items-center gap-1.5 rounded-full border border-[#e4e4de] bg-[#fafaf8] px-2.5 py-0.5 text-[#141413]"
                      >
                        <Music className="h-3 w-3 text-[#ea580c]" />
                        {b.name}
                        {b.isDefault === 1 && <em className="not-italic text-[#15803d]">(默认)</em>}
                        <button
                          type="button"
                          onClick={() => onDeleteBgm(b.id)}
                          aria-label={`删除 ${b.name}`}
                          className="text-[#a1a1aa] hover:text-[#b91c1c]"
                        >
                          ×
                        </button>
                      </span>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap gap-4 text-xs text-[#141413]">
                    <label className="flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={antiDup}
                        onChange={(e) => setAntiDup(e.target.checked)}
                        className="accent-[#ea580c]"
                      />
                      <span>开启矩阵防重扰动（镜头Hash排重 + 微变速 + 微调色）</span>
                    </label>
                    <label className="flex cursor-pointer items-center gap-1.5">
                      <input
                        type="checkbox"
                        checked={fastPreview}
                        onChange={(e) => setFastPreview(e.target.checked)}
                        className="accent-[#ea580c]"
                      />
                      <span>540p 极速出片（取消则 1080p）</span>
                    </label>
                  </div>

                  <button
                    type="button"
                    disabled={selectedAccountIds.length === 0 || generatingMatrix}
                    onClick={() =>
                      onBatchGenerateMatrix({
                        productId: activeProduct.id,
                        accountIds: selectedAccountIds,
                        countPerAccount,
                        templateOverride,
                        bgmTone,
                        bgmTrackId: bgmTrackId.startsWith('synth') ? 'synth' : bgmTrackId,
                        enableAntiDupPerturb: antiDup,
                        fastPreview,
                      })
                    }
                    className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-5 py-2.5 text-xs font-semibold text-white shadow-sm hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    <Sparkles className="h-4 w-4" />
                    {generatingMatrix
                      ? '正在矩阵去重编排...'
                      : `一键批量生产 ${selectedAccountIds.length * countPerAccount} 条去重成片`}
                  </button>
                </div>
              </div>

              {/* 本单品最近批次渲染进度预览 */}
              {productVariants.length > 0 && (
                <div className="mt-4">
                  <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-[#62625d]">
                    <Film className="h-3.5 w-3.5 text-[#ea580c]" />
                    <span>本单品近期矩阵成片（共 {productVariants.length} 条）</span>
                  </div>
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {productVariants.slice(0, 6).map((v) => (
                      <div
                        key={v.id}
                        className="flex items-center gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2.5 text-xs"
                      >
                        {v.coverUrl ? (
                          <img
                            src={v.coverUrl}
                            alt={v.title}
                            className="h-16 w-10 shrink-0 rounded-lg object-cover border border-[#e4e4df]"
                          />
                        ) : (
                          <div className="flex h-16 w-10 shrink-0 items-center justify-center rounded-lg bg-[#141413] font-mono text-[10px] font-bold text-[#fb923c]">
                            {v.progress}%
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1">
                            <span className="rounded bg-[#141413] px-1 py-0.5 font-mono text-[9px] text-[#fb923c]">
                              {v.trackingCode}
                            </span>
                            <span className="truncate font-semibold text-[#141413]">{v.title}</span>
                          </div>
                          <div className="mt-1 truncate text-[11px] text-[#62625d]">
                            {v.currentStep}
                          </div>
                          <div className="mt-1 flex items-center gap-1.5 text-[10px]">
                            <span className="rounded bg-white px-1.5 py-0.5 border border-[#e4e4df]">
                              指纹 {v.combinationHash.slice(0, 6)}
                            </span>
                            <span
                              className={`rounded px-1.5 py-0.5 font-semibold ${
                                v.reviewStatus === 'approved'
                                  ? 'bg-[#dcfce7] text-[#15803d]'
                                  : v.reviewStatus === 'rejected'
                                    ? 'bg-[#fee2e2] text-[#b91c1c]'
                                    : 'bg-[#fff4ed] text-[#c2410c]'
                              }`}
                            >
                              {v.reviewStatus === 'approved'
                                ? '已过审'
                                : v.reviewStatus === 'rejected'
                                  ? '已打回'
                                  : v.reviewStatus === 'discarded'
                                    ? '已淘汰'
                                    : '待审片'}
                            </span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  )
}
