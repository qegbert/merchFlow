/** P3 独立一级视图：AI 联网搜索爆品趋势与消费者痛点交叉统计（支持博查/Tavily/Serper 或公开语料） */

import { useEffect, useState } from 'react'
import {
  AlertCircle,
  Check,
  ExternalLink,
  Flame,
  Globe,
  PlusCircle,
  Search,
  Sparkles,
  Trash2,
} from 'lucide-react'
import type {
  SearchProvidersOverview,
  TrendCandidateItem,
  TrendDiscoveryRunItem,
} from '../types/v2Types'

interface TrendDiscoveryViewProps {
  searchOverview: SearchProvidersOverview | undefined
  runs: TrendDiscoveryRunItem[]
  savingSearchCfg: boolean
  runningDiscovery: boolean
  adoptingTitle: string | null
  onSaveSearchConfig: (payload: {
    providerId: string
    apiKey?: string
    apiBase?: string
    activate?: boolean
  }) => void
  onClearSearchConfig: (providerId: string) => void
  onRunDiscovery: (payload: {
    category: string
    keyword: string
    priceMin: number
    priceMax: number
    manualCorpus?: string
  }) => void
  onAdoptCandidate: (payload: {
    title: string
    category: string
    price: number
    commissionRate: number
    sellingPoints: string[]
    corePainPoint?: string
    hookSample?: string
  }) => void
}

const CATEGORIES = ['居家百货', '个护小家电', '服饰配饰', '厨房好物', '数码配件', '美妆护肤', '户外露营']

export function TrendDiscoveryView({
  searchOverview,
  runs,
  savingSearchCfg,
  runningDiscovery,
  adoptingTitle,
  onSaveSearchConfig,
  onClearSearchConfig,
  onRunDiscovery,
  onAdoptCandidate,
}: TrendDiscoveryViewProps) {
  const [showConfig, setShowConfig] = useState(false)
  const [providerId, setProviderId] = useState('bocha')
  const [apiKey, setApiKey] = useState('')
  const [apiBase, setApiBase] = useState('')

  const [category, setCategory] = useState('居家百货')
  const [keyword, setKeyword] = useState('')
  const [priceMin, setPriceMin] = useState(19)
  const [priceMax, setPriceMax] = useState(69)
  const [manualCorpus, setManualCorpus] = useState('')
  const [selectedRunId, setSelectedRunId] = useState('')

  useEffect(() => {
    if (searchOverview?.activeProviderId && searchOverview.activeProviderId !== 'none') {
      setProviderId(searchOverview.activeProviderId)
    }
  }, [searchOverview?.activeProviderId])

  useEffect(() => {
    if (runs.length > 0 && !selectedRunId) {
      setSelectedRunId(runs[0].id)
    }
  }, [runs, selectedRunId])

  const activeRun = runs.find((r) => r.id === selectedRunId) ?? runs[0]
  const currentPreset = searchOverview?.providers.find((p) => p.providerId === providerId)

  const handleAdopt = (cand: TrendCandidateItem) => {
    onAdoptCandidate({
      title: cand.title,
      category: cand.category || category,
      price: cand.estimatedPrice || 39.9,
      commissionRate: 25,
      sellingPoints: cand.sellingPoints,
      corePainPoint: cand.corePainPoint,
      hookSample: cand.hookSample,
    })
  }

  return (
    <div className="space-y-4">
      {/* 顶部紧凑联网搜索引擎状态栏 */}
      <div className="rounded-xl border border-[#e4e4de] bg-white px-4 py-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs">
            <Globe className={`h-4 w-4 ${searchOverview?.ready ? 'text-[#15803d]' : 'text-[#ea580c]'}`} />
            <span className="font-semibold text-[#141413]">联网搜索引擎：</span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                searchOverview?.ready
                  ? 'bg-[#f0fdf4] text-[#15803d]'
                  : 'bg-[#fff4ed] text-[#c2410c]'
              }`}
            >
              {searchOverview?.activeDisplayName ?? '检测中...'}
            </span>
          </div>
          <button
            type="button"
            onClick={() => setShowConfig((v) => !v)}
            className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
          >
            {showConfig ? '收起搜索配置' : '配置联网搜索 API Key（博查 / Tavily / Serper）'}
          </button>
        </div>

        {showConfig && (
          <div className="mt-3 space-y-2.5 border-t border-[#e4e4de] pt-3 text-xs">
            <div className="grid grid-cols-1 gap-2 md:grid-cols-12">
              <select
                value={providerId}
                onChange={(e) => {
                  const id = e.target.value
                  setProviderId(id)
                  const p = searchOverview?.providers.find((x) => x.providerId === id)
                  if (p) setApiBase(p.configuredBaseUrl)
                }}
                className="merchFieldInput text-xs md:col-span-4"
              >
                {(searchOverview?.providers ?? []).map((p) => (
                  <option key={p.providerId} value={p.providerId}>
                    {p.displayName} {p.hasApiKey ? `(${p.maskedApiKey})` : ''}
                  </option>
                ))}
              </select>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={currentPreset?.keyPlaceholder ?? '填入搜索厂商 API Key'}
                className="merchFieldInput text-xs md:col-span-4"
              />
              <input
                type="text"
                value={apiBase}
                onChange={(e) => setApiBase(e.target.value)}
                placeholder="可选自定义地址（默认使用官方端点）"
                className="merchFieldInput text-xs md:col-span-2"
              />
              <div className="flex gap-1.5 md:col-span-2">
                <button
                  type="button"
                  disabled={savingSearchCfg}
                  onClick={() => {
                    onSaveSearchConfig({
                      providerId,
                      apiKey,
                      apiBase: apiBase || undefined,
                      activate: true,
                    })
                    setApiKey('')
                  }}
                  className="flex-1 rounded-lg bg-[#141413] px-3 py-1.5 font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                >
                  保存启用
                </button>
                {currentPreset?.hasApiKey && (
                  <button
                    type="button"
                    onClick={() => onClearSearchConfig(providerId)}
                    title="清除该引擎密钥"
                    className="rounded-lg border border-[#fecaca] px-2 text-[#b91c1c] hover:bg-[#fef2f2]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
            {currentPreset && <p className="text-[11px] text-[#62625d]">{currentPreset.docHint}</p>}
          </div>
        )}
      </div>

      {/* 调研任务发起表单 */}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!keyword.trim()) return
          onRunDiscovery({
            category,
            keyword: keyword.trim(),
            priceMin,
            priceMax,
            manualCorpus: manualCorpus.trim() || undefined,
          })
        }}
        className="space-y-3 rounded-2xl border border-[#e4e4de] bg-white p-5"
      >
        <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
          <label className="block text-xs md:col-span-2">
            <span className="mb-1 block font-semibold text-[#62625d]">目标类目</span>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="merchFieldInput text-xs"
            >
              {CATEGORIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          <label className="block text-xs md:col-span-5">
            <span className="mb-1 block font-semibold text-[#62625d]">爆品 / 场景关键词（必填）</span>
            <input
              type="text"
              required
              value={keyword}
              onChange={(e) => setKeyword(e.target.value)}
              placeholder="例如：夏季便携降温风扇 / 厨房免打孔收纳 / 便携榨汁杯"
              className="merchFieldInput text-xs"
            />
          </label>

          <label className="block text-xs md:col-span-1">
            <span className="mb-1 block font-semibold text-[#62625d]">最低价 ¥</span>
            <input
              type="number"
              min={1}
              value={priceMin}
              onChange={(e) => setPriceMin(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>

          <label className="block text-xs md:col-span-1">
            <span className="mb-1 block font-semibold text-[#62625d]">最高价 ¥</span>
            <input
              type="number"
              min={1}
              value={priceMax}
              onChange={(e) => setPriceMax(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>

          <div className="flex items-end md:col-span-3">
            <button
              type="submit"
              disabled={runningDiscovery || !keyword.trim()}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#ea580c] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
            >
              <Search className="h-4 w-4" />
              {runningDiscovery ? '正在全网检索统计...' : '启动 AI 爆品与痛点统计'}
            </button>
          </div>
        </div>

        <details className="rounded-xl border border-[#e4e4de] bg-[#fafaf8] px-3.5 py-2.5 text-xs">
          <summary className="cursor-pointer font-semibold text-[#62625d]">
            可选：粘贴公开评测文章 / 团长推荐群文本 / 评论区吐槽（未配搜索 API Key 时也可直接交叉统计）
          </summary>
          <textarea
            rows={4}
            value={manualCorpus}
            onChange={(e) => setManualCorpus(e.target.value)}
            placeholder="粘贴多段公开榜单摘要、商品卖点或消费者真实差评吐槽，系统会自动提取高频爆品、价格带与前3秒痛点钩子..."
            className="merchFieldInput mt-2 text-xs"
          />
        </details>
      </form>

      {/* 调研统计结果展示区 */}
      {activeRun ? (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* 左侧：高频候选爆品卡片列表 */}
          <section className="space-y-3 xl:col-span-8">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e4e4de] bg-white px-4 py-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <Flame className="h-4 w-4 text-[#ea580c]" />
                  <h2 className="text-sm font-bold text-[#141413]">
                    「{activeRun.keyword}」爆品交叉统计结果（{activeRun.candidates.length} 款候选）
                  </h2>
                  <span className="rounded-full bg-[#f5f5f2] px-2 py-0.5 font-mono text-[10px] text-[#62625d]">
                    来源 {activeRun.sourceCount} 条 · 引擎 {activeRun.searchEngineUsed}
                  </span>
                </div>
                <p className="mt-1 text-xs text-[#62625d]">{activeRun.summary}</p>
              </div>
              {runs.length > 1 && (
                <select
                  value={activeRun.id}
                  onChange={(e) => setSelectedRunId(e.target.value)}
                  className="merchFieldInput w-52 text-xs"
                >
                  {runs.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.keyword} ({r.sourceCount}源)
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="space-y-3">
              {activeRun.candidates.map((cand, idx) => (
                <article
                  key={idx}
                  className="rounded-2xl border border-[#e4e4de] bg-white p-4 transition hover:border-[#d4d4cc]"
                >
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="numTabular rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#fb923c]">
                          跨源提及 ×{cand.mentionCount}
                        </span>
                        <h3 className="text-sm font-bold text-[#141413]">{cand.title}</h3>
                        <span className="numTabular rounded-full bg-[#fff4ed] px-2 py-0.5 text-xs font-bold text-[#c2410c]">
                          参考价 ¥{cand.estimatedPrice}
                        </span>
                      </div>

                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {cand.sellingPoints.map((pt, pIdx) => (
                          <span
                            key={pIdx}
                            className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-2 py-0.5 text-[11px] text-[#141413]"
                          >
                            ✓ {pt}
                          </span>
                        ))}
                      </div>

                      {cand.hookSample && (
                        <div className="mt-2.5 rounded-xl border border-[#fed7aa] bg-[#fffaf5] px-3 py-2 text-xs">
                          <span className="font-semibold text-[#c2410c]">痛点转前 3 秒钩子：</span>
                          <span className="text-[#141413]">{cand.hookSample}</span>
                        </div>
                      )}

                      <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-[#62625d]">
                        <span className="inline-flex items-center gap-1">
                          <AlertCircle className="h-3 w-3 text-[#d97706]" />
                          {cand.commissionNote}
                        </span>
                        {cand.sourceUrls.map((u, uIdx) => (
                          <a
                            key={uIdx}
                            href={u}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-[#ea580c] hover:underline"
                          >
                            来源 {uIdx + 1} <ExternalLink className="h-3 w-3" />
                          </a>
                        ))}
                      </div>
                    </div>

                    <button
                      type="button"
                      disabled={adoptingTitle === cand.title}
                      onClick={() => handleAdopt(cand)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-[#141413] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
                    >
                      {adoptingTitle === cand.title ? (
                        <Check className="h-3.5 w-3.5 text-[#22c55e]" />
                      ) : (
                        <PlusCircle className="h-3.5 w-3.5 text-[#fb923c]" />
                      )}
                      {adoptingTitle === cand.title ? '导入中...' : '一键采纳入单品池'}
                    </button>
                  </div>
                </article>
              ))}
            </div>
          </section>

          {/* 右侧：消费者高频吐槽痛点墙 & 爆款标题公式 */}
          <aside className="space-y-4 xl:col-span-4">
            <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
              <div className="flex items-center gap-1.5 text-sm font-bold text-[#141413]">
                <Sparkles className="h-4 w-4 text-[#ea580c]" />
                高频消费者吐槽痛点统计
              </div>
              <p className="mt-0.5 text-[11px] text-[#62625d]">
                直接用于带货视频 `painPoint` 与前 3 秒反转话术
              </p>
              <div className="mt-3 space-y-2">
                {activeRun.painPointStats.map((item, i) => (
                  <div key={i} className="rounded-xl border border-[#e4e4de] bg-[#fafaf8] p-2.5 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-[#b91c1c]">痛点：{item.painPoint}</span>
                      <span className="numTabular rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#62625d] border border-[#e4e4de]">
                        提及 {item.mentions} 次
                      </span>
                    </div>
                    <p className="mt-1 text-[11px] text-[#3f3f3c]">建议开场：{item.hookSuggestion}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
              <div className="text-sm font-bold text-[#141413]">提炼爆款标题公式</div>
              <div className="mt-2.5 space-y-2 text-xs">
                {activeRun.titlePatterns.map((tp, i) => (
                  <div key={i} className="rounded-xl border border-[#e4e4de] bg-[#fafaf8] p-2.5 text-[#141413]">
                    {i + 1}. {tp}
                  </div>
                ))}
              </div>
            </div>
          </aside>
        </div>
      ) : (
        <div className="rounded-2xl border border-dashed border-[#e4e4de] bg-white p-12 text-center text-xs text-[#62625d]">
          输入类目与关键词，配置博查/Tavily 搜索 API Key（或展开下方粘贴公开榜单/评论文本），即可生成跨来源爆品与消费者痛点统计报告，一键导入单品混剪车间。
        </div>
      )}
    </div>
  )
}
