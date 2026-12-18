/** V2 页面 03：单品爆款项目 + 5 槽位分桶镜头库 + 长原片自动切镜拆条 + 矩阵去重批量混剪车间 */

import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  Clapperboard,
  Film,
  Mic,
  Plus,
  Scissors,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react'
import type { ProductCreatePayload, ProductItem } from '../types/merchFlowTypes'
import type {
  AccountProfileItem,
  AsrProviderStatus,
  BucketType,
  ClipBucketAssetItem,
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
  variants: VideoVariantItem[]
  templates: V2TemplateMeta[]
  buckets: Array<{ id: BucketType; label: string }>
  videoOverview: VideoHubOverview | undefined
  asrStatus: AsrProviderStatus | undefined
  asrBreakdownResult: VideoAsrBreakdownResult | null
  uploadingClip: boolean
  splittingVideo: boolean
  breakingDownVideo: boolean
  generatingAiClip: boolean
  generatingMatrix: boolean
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
    enableAntiDupPerturb: boolean
    fastPreview: boolean
  }) => void
  onGoReview: () => void
}

export function CampaignStudioView({
  products,
  activeProductId,
  accounts,
  clips,
  variants,
  templates,
  buckets,
  videoOverview,
  asrStatus,
  asrBreakdownResult,
  uploadingClip,
  splittingVideo,
  breakingDownVideo,
  generatingAiClip,
  generatingMatrix,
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
  onGoReview,
}: CampaignStudioViewProps) {
  const csvInputRef = useRef<HTMLInputElement>(null)
  const splitInputRef = useRef<HTMLInputElement>(null)
  const asrVideoInputRef = useRef<HTMLInputElement>(null)
  const bucketInputRef = useRef<HTMLInputElement>(null)

  const [uploadTargetBucket, setUploadTargetBucket] = useState<BucketType>('hook')
  const [selectedAccountIds, setSelectedAccountIds] = useState<string[]>([])
  const [countPerAccount, setCountPerAccount] = useState(2)
  const [templateOverride, setTemplateOverride] = useState<
    'accountDefault' | 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  >('accountDefault')
  const [bgmTone, setBgmTone] = useState<'upbeat' | 'warm' | 'minimal'>('upbeat')
  const [antiDup, setAntiDup] = useState(true)
  const [fastPreview, setFastPreview] = useState(true)
  const [showAddProduct, setShowAddProduct] = useState(false)
  const [newTitle, setNewTitle] = useState('')
  const [newPrice, setNewPrice] = useState('29.9')
  const [newComm, setNewComm] = useState('35')
  const [showAiVideoBar, setShowAiVideoBar] = useState(false)
  const [showAsrBar, setShowAsrBar] = useState(false)
  const [asrFallbackText, setAsrFallbackText] = useState('')
  const [asrAlsoSplit, setAsrAlsoSplit] = useState(true)
  const [aiClipBucket, setAiClipBucket] = useState<BucketType>('hook')
  const [aiClipPrompt, setAiClipPrompt] = useState('')
  const [aiRefImageClipId, setAiRefImageClipId] = useState('')

  const activeProduct = products.find((p) => p.id === activeProductId) ?? products[0]
  const enabledAccounts = accounts.filter((a) => a.enabled === 1)

  useEffect(() => {
    if (selectedAccountIds.length === 0 && enabledAccounts.length > 0) {
      setSelectedAccountIds(enabledAccounts.slice(0, 2).map((a) => a.id))
    }
  }, [accounts])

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

                  <label className="block text-xs">
                    <span className="mb-1 block font-medium text-[#62625d]">BGM 风格</span>
                    <select
                      value={bgmTone}
                      onChange={(e) => setBgmTone(e.target.value as 'upbeat' | 'warm' | 'minimal')}
                      className="merchFieldInput text-xs"
                    >
                      <option value="upbeat">轻快热卖节拍</option>
                      <option value="warm">温暖生活安利</option>
                      <option value="minimal">极简测评质感</option>
                    </select>
                  </label>
                </div>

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
