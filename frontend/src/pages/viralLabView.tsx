/** 爆款实验室视图：参考爆款四段式拆解 + AI 多风格脚本裂变 + 分镜微调与合规检测 */

import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, Dna, Film, ShieldCheck, Sparkles, Wand2 } from 'lucide-react'
import type {
  ProductItem,
  ReferenceBreakdownItem,
  ScriptVariantItem,
  StoryboardDsl,
  WinningGeneProfile,
} from '../types/merchFlowTypes'

interface ViralLabViewProps {
  products: ProductItem[]
  activeProductId: string
  breakdowns: ReferenceBreakdownItem[]
  scripts: ScriptVariantItem[]
  geneProfile: WinningGeneProfile | undefined
  busyBreakdown: boolean
  busyGenerate: boolean
  onChangeProduct: (productId: string) => void
  onAnalyzeBreakdown: (payload: {
    productId: string
    sourceLabel: string
    rawTranscript: string
  }) => void
  onAnalyzeVideoBreakdown: (productId: string, file: File, hintTranscript: string) => void
  onGenerateScripts: (payload: {
    productId: string
    breakdownId: string | null
    count: number
    styles: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    enableComplianceFilter: boolean
    useWinningGene: boolean
  }) => void
  onSaveScriptDsl: (scriptId: string, dsl: StoryboardDsl) => void
  onSendScriptsToStudio: (scriptIds: string[]) => void
}

const DEFAULT_SAMPLE =
  '千万别再花大几百买占地方的笨重款了！每次用完清洗比做饭还累。看看这款全网热销的迷你便携神器，单手操作 40 秒搞定，而且一键自动冲洗完全不费劲。今天限时福利一杯奶茶钱直接带走，点下方链接马上拍！'

const ALL_STYLES = ['痛点反转', '实测对比', '场景安利']

export function ViralLabView({
  products,
  activeProductId,
  breakdowns,
  scripts,
  geneProfile,
  busyBreakdown,
  busyGenerate,
  onChangeProduct,
  onAnalyzeBreakdown,
  onAnalyzeVideoBreakdown,
  onGenerateScripts,
  onSaveScriptDsl,
  onSendScriptsToStudio,
}: ViralLabViewProps) {
  const refVideoInputRef = useRef<HTMLInputElement>(null)
  const [sourceLabel, setSourceLabel] = useState('爆款素人参考脚本 #01')
  const [rawTranscript, setRawTranscript] = useState(DEFAULT_SAMPLE)
  const [count, setCount] = useState(3)
  const [selectedStyles, setSelectedStyles] = useState<string[]>(ALL_STYLES)
  const [templateId, setTemplateId] = useState<
    'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  >('commerceHighlightV1')
  const [enableCompliance, setEnableCompliance] = useState(true)
  const [useWinningGene, setUseWinningGene] = useState(true)
  const [checkedScriptIds, setCheckedScriptIds] = useState<string[]>([])
  const [editingScriptId, setEditingScriptId] = useState<string | null>(null)
  const [draftDsl, setDraftDsl] = useState<StoryboardDsl | null>(null)

  const latestBreakdown = breakdowns[0]

  useEffect(() => {
    setCheckedScriptIds((prev) => prev.filter((id) => scripts.some((s) => s.id === id)))
  }, [scripts])

  const toggleStyle = (style: string) => {
    setSelectedStyles((prev) =>
      prev.includes(style) ? (prev.length > 1 ? prev.filter((s) => s !== style) : prev) : [...prev, style],
    )
  }

  const toggleScriptCheck = (id: string) => {
    setCheckedScriptIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  const startEditing = (script: ScriptVariantItem) => {
    setEditingScriptId(script.id)
    setDraftDsl(structuredClone(script.scenesDsl))
  }

  return (
    <div className="space-y-5">
      {/* 顶部当前目标商品切换条 */}
      <div className="flex flex-col justify-between gap-3 rounded-2xl border border-[#e4e4df] bg-white p-4 sm:flex-row sm:items-center">
        <div className="flex flex-1 items-center gap-3">
          <span className="shrink-0 text-xs font-semibold uppercase tracking-wide text-[#62625d]">
            目标商品
          </span>
          <select
            aria-label="选择目标商品"
            value={activeProductId}
            onChange={(e) => onChangeProduct(e.target.value)}
            className="merchFieldInput max-w-xl"
          >
            {products.map((item) => (
              <option key={item.id} value={item.id}>
                [{item.aiScore}分] {item.title}（¥{item.price} · 佣金 {item.commissionRate}%）
              </option>
            ))}
          </select>
        </div>

        <button
          type="button"
          disabled={checkedScriptIds.length === 0 && scripts.length === 0}
          onClick={() =>
            onSendScriptsToStudio(
              checkedScriptIds.length > 0 ? checkedScriptIds : scripts.slice(0, 3).map((s) => s.id),
            )
          }
          className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
        >
          <span>
            送入视频批量工厂 ({checkedScriptIds.length > 0 ? checkedScriptIds.length : Math.min(3, scripts.length)} 条)
          </span>
          <ArrowRight className="h-3.5 w-3.5" />
        </button>
      </div>

      {/* 左右双栏布局：左侧参考拆解，右侧脚本批量裂变 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* 左侧：参考爆款拆解区 */}
        <section className="space-y-4 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-5">
          <div>
            <h3 className="text-sm font-semibold text-[#141413]">Step 1 · 参考爆款四段式结构拆解</h3>
            <p className="mt-0.5 text-xs text-[#62625d]">
              粘贴参考爆款口播文本，提取黄金钩子、痛点递进、实测展示与转化引导节奏。
            </p>
          </div>

          <div className="space-y-3">
            <div>
              <label htmlFor="ref-label" className="mb-1 block text-xs font-medium text-[#62625d]">
                样本标注名称
              </label>
              <input
                id="ref-label"
                type="text"
                value={sourceLabel}
                onChange={(e) => setSourceLabel(e.target.value)}
                className="merchFieldInput"
              />
            </div>

            <div>
              <label htmlFor="ref-text" className="mb-1 block text-xs font-medium text-[#62625d]">
                参考爆款口播全文
              </label>
              <textarea
                id="ref-text"
                rows={5}
                value={rawTranscript}
                onChange={(e) => setRawTranscript(e.target.value)}
                className="merchFieldInput resize-y"
              />
            </div>

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <button
                type="button"
                disabled={!activeProductId || busyBreakdown || rawTranscript.trim().length < 10}
                onClick={() =>
                  onAnalyzeBreakdown({
                    productId: activeProductId,
                    sourceLabel,
                    rawTranscript,
                  })
                }
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#141413] px-3 py-2.5 text-xs font-semibold text-white transition hover:bg-[#2d2d2b] disabled:opacity-50"
              >
                <Wand2 className="h-3.5 w-3.5" />
                {busyBreakdown ? '正在拆解...' : '拆解口播文本结构'}
              </button>

              <input
                ref={refVideoInputRef}
                type="file"
                accept="video/mp4,video/quicktime,video/webm,audio/mpeg,audio/wav"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f && activeProductId) {
                    onAnalyzeVideoBreakdown(activeProductId, f, rawTranscript)
                    e.target.value = ''
                  }
                }}
              />
              <button
                type="button"
                disabled={!activeProductId || busyBreakdown}
                onClick={() => refVideoInputRef.current?.click()}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#ea580c] bg-[#fff4ed] px-3 py-2.5 text-xs font-semibold text-[#c2410c] transition hover:bg-[#ffedd5] disabled:opacity-50"
              >
                <Film className="h-3.5 w-3.5" />
                上传参考视频真解析
              </button>
            </div>
          </div>

          {latestBreakdown && (
            <div className="space-y-3 border-t border-[#e4e4df] pt-4">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#141413]">最新拆解结构树</span>
                <span className="rounded-full border border-[#e4e4df] bg-[#fafaf8] px-2 py-0.5 text-[11px] text-[#62625d]">
                  建议时长 {latestBreakdown.storyboardAnalysis.recommendedDurationSec ?? 14}s
                </span>
              </div>
              {latestBreakdown.storyboardAnalysis.videoMeta && (
                <div className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] px-3 py-2 text-[11px] text-[#15803d]">
                  <div className="font-semibold">
                    视频实测解析：{latestBreakdown.storyboardAnalysis.videoMeta.fileName}（
                    {latestBreakdown.storyboardAnalysis.videoMeta.transcriptSource}）
                  </div>
                  <div className="numTabular mt-0.5">
                    检测镜头切点（秒）：
                    {latestBreakdown.storyboardAnalysis.videoMeta.detectedSceneCuts.join('s → ')}s
                  </div>
                </div>
              )}
              {latestBreakdown.storyboardAnalysis.pacingSummary && (
                <p className="rounded-xl bg-[#fff4ed] px-3 py-2 text-xs text-[#9a3412]">
                  {latestBreakdown.storyboardAnalysis.pacingSummary}
                </p>
              )}
              <div className="space-y-2">
                {(latestBreakdown.storyboardAnalysis.segments ?? []).map((seg, idx) => (
                  <div
                    key={`${seg.role}-${idx}`}
                    className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3"
                  >
                    <div className="text-xs font-semibold text-[#ea580c]">{seg.label}</div>
                    <p className="mt-1 text-xs leading-relaxed text-[#141413]">{seg.text}</p>
                    <div className="mt-1 text-[11px] text-[#62625d]">镜头建议：{seg.visualHint}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        {/* 右侧：AI 脚本裂变与编辑区 */}
        <section className="space-y-4 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-7">
          <div>
            <h3 className="text-sm font-semibold text-[#141413]">Step 2 · AI 批量裂变声明式分镜脚本</h3>
            <p className="mt-0.5 text-xs text-[#62625d]">
              一键产出多套差异化带货话术与标准 JSON 分镜 DSL，自动拦截广告法限流词。
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-4 sm:grid-cols-3">
            <div>
              <label htmlFor="gen-count" className="mb-1 block text-xs font-medium text-[#62625d]">
                裂变数量 (1-10 条)
              </label>
              <input
                id="gen-count"
                type="number"
                min={1}
                max={10}
                value={count}
                onChange={(e) => setCount(Number(e.target.value))}
                className="merchFieldInput numTabular"
              />
            </div>

            <div>
              <label htmlFor="gen-tpl" className="mb-1 block text-xs font-medium text-[#62625d]">
                绑定渲染模板
              </label>
              <select
                id="gen-tpl"
                value={templateId}
                onChange={(e) =>
                  setTemplateId(
                    e.target.value as 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1',
                  )
                }
                className="merchFieldInput"
              >
                <option value="commerceHighlightV1">爆款大字卡点模板</option>
                <option value="comparisonSplitV1">硬核实测对比模板</option>
                <option value="minimalReviewV1">极简好物种草模板</option>
              </select>
            </div>

            <div>
              <span className="mb-1 block text-xs font-medium text-[#62625d]">风格组合</span>
              <div className="flex flex-wrap gap-1.5 pt-1">
                {ALL_STYLES.map((st) => {
                  const active = selectedStyles.includes(st)
                  return (
                    <button
                      key={st}
                      type="button"
                      onClick={() => toggleStyle(st)}
                      className={`rounded-lg border px-2 py-1 text-xs font-medium transition ${
                        active
                          ? 'border-[#ea580c] bg-[#fff4ed] text-[#ea580c]'
                          : 'border-[#e4e4df] bg-white text-[#62625d]'
                      }`}
                    >
                      {st}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="space-y-2.5 sm:col-span-3">
              {geneProfile && geneProfile.totalRecords > 0 && (
                <div className="flex items-start gap-2 rounded-lg border border-[#fed7aa] bg-[#fffaf5] px-3 py-2 text-[11px] text-[#9a3412]">
                  <Dna className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#ea580c]" />
                  <div>
                    <span className="font-semibold">实盘数据反哺已就绪：</span>
                    {geneProfile.promptInjectionPreview}
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-4">
                  <label className="flex items-center gap-2 text-xs text-[#141413]">
                    <input
                      type="checkbox"
                      checked={enableCompliance}
                      onChange={(e) => setEnableCompliance(e.target.checked)}
                      className="accent-[#ea580c]"
                    />
                    <span>广告法极限词自动替换</span>
                  </label>
                  <label className="flex items-center gap-2 text-xs font-medium text-[#c2410c]">
                    <input
                      type="checkbox"
                      checked={useWinningGene}
                      onChange={(e) => setUseWinningGene(e.target.checked)}
                      className="accent-[#ea580c]"
                    />
                    <span>注入历史高 ROI 基因反哺</span>
                  </label>
                </div>

                <button
                  type="button"
                  disabled={!activeProductId || busyGenerate}
                  onClick={() =>
                    onGenerateScripts({
                      productId: activeProductId,
                      breakdownId: latestBreakdown?.id ?? null,
                      count,
                      styles: selectedStyles,
                      templateId,
                      enableComplianceFilter: enableCompliance,
                      useWinningGene,
                    })
                  }
                  className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  {busyGenerate ? '正在批量裂变...' : `一键生成 ${count} 套分镜脚本`}
                </button>
              </div>
            </div>
          </div>

          {/* 脚本变体卡片列表 */}
          <div className="space-y-3">
            {scripts.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#e4e4df] py-10 text-center text-xs text-[#62625d]">
                当前商品还没有生成的脚本变体，点击上方按钮一键批量裂变。
              </div>
            ) : (
              scripts.map((script) => {
                const isChecked = checkedScriptIds.includes(script.id)
                const isEditing = editingScriptId === script.id && draftDsl
                return (
                  <article
                    key={script.id}
                    className={`rounded-xl border p-4 transition ${
                      isChecked
                        ? 'border-[#ea580c] bg-[#fffaf5]'
                        : 'border-[#e4e4df] bg-white'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="flex cursor-pointer items-center gap-2.5">
                        <input
                          type="checkbox"
                          checked={isChecked}
                          onChange={() => toggleScriptCheck(script.id)}
                          className="h-4 w-4 accent-[#ea580c]"
                        />
                        <span className="text-sm font-semibold text-[#141413]">{script.title}</span>
                        <span className="rounded-full bg-[#efefeb] px-2 py-0.5 text-[11px] font-medium text-[#141413]">
                          {script.styleTag}
                        </span>
                        <span className="numTabular text-xs text-[#62625d]">
                          约 {script.estimatedDurationSec}s
                        </span>
                      </label>

                      <div className="flex items-center gap-2">
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#f0fdf4] px-2 py-0.5 text-[11px] font-medium text-[#15803d]">
                          <ShieldCheck className="h-3 w-3" />
                          {script.complianceFixes.length > 0
                            ? `已自动修正 ${script.complianceFixes.length} 处违禁词`
                            : '合规检测通过'}
                        </span>
                        {!isEditing ? (
                          <button
                            type="button"
                            onClick={() => startEditing(script)}
                            className="rounded-lg border border-[#e4e4df] px-2.5 py-1 text-xs font-medium text-[#62625d] hover:bg-[#efefeb]"
                          >
                            微调分镜
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => {
                              if (draftDsl) onSaveScriptDsl(script.id, draftDsl)
                              setEditingScriptId(null)
                            }}
                            className="inline-flex items-center gap-1 rounded-lg bg-[#15803d] px-2.5 py-1 text-xs font-semibold text-white"
                          >
                            <Check className="h-3 w-3" />
                            保存分镜
                          </button>
                        )}
                      </div>
                    </div>

                    {/* 分镜列表预览 / 内联编辑 */}
                    <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {(isEditing ? draftDsl.scenes : script.scenesDsl.scenes).map((scene, idx) => (
                        <div
                          key={scene.sceneId}
                          className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] p-2.5 text-xs"
                        >
                          <div className="mb-1 flex items-center justify-between">
                            <span className="font-semibold text-[#ea580c]">
                              分镜 0{idx + 1} · {scene.overlay.badgeText || scene.role}
                            </span>
                            <span className="numTabular text-[11px] text-[#62625d]">
                              {scene.durationSec}s
                            </span>
                          </div>
                          {isEditing && draftDsl ? (
                            <textarea
                              rows={2}
                              value={scene.narration}
                              onChange={(e) => {
                                const next = structuredClone(draftDsl)
                                next.scenes[idx].narration = e.target.value
                                setDraftDsl(next)
                              }}
                              className="merchFieldInput text-xs"
                            />
                          ) : (
                            <p className="leading-relaxed text-[#141413]">{scene.narration}</p>
                          )}
                        </div>
                      ))}
                    </div>
                  </article>
                )
              })
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
