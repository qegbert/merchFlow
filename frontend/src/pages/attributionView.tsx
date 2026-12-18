/** V2 页面 05：单视频真实归因复盘台账 + 原样平台 CSV 自动对账 + 爆款一键追裂 */

import { useId, useRef, useState } from 'react'
import { Download, Flame, Plus, Sparkles, Upload } from 'lucide-react'
import type {
  AccountProfileItem,
  VideoPerformanceItem,
  VideoVariantItem,
  WinningGeneInsights,
} from '../types/v2Types'

interface AttributionViewProps {
  variants: VideoVariantItem[]
  accounts: AccountProfileItem[]
  performances: VideoPerformanceItem[]
  winningGenes: WinningGeneInsights | undefined
  forkingId: string | null
  importingCsv: boolean
  onImportCsv: (file: File) => void
  onRecordPerformance: (payload: {
    videoVariantId: string
    impressions: number
    hookRetention3s: number
    completionRate: number
    clicks: number
    orders: number
    gmv: number
    adSpend: number
  }) => void
  onForkWinner: (videoVariantId: string) => void
}

export function AttributionView({
  variants,
  accounts,
  performances,
  winningGenes,
  forkingId,
  importingCsv,
  onImportCsv,
  onRecordPerformance,
  onForkWinner,
}: AttributionViewProps) {
  const csvInputRef = useRef<HTMLInputElement>(null)
  const tableCaptionId = useId()

  const [showManual, setShowManual] = useState(false)
  const [selectedVideoId, setSelectedVideoId] = useState('')
  const [impressions, setImpressions] = useState(32000)
  const [hook3s, setHook3s] = useState(46.5)
  const [completion, setCompletion] = useState(28.2)
  const [orders, setOrders] = useState(64)
  const [gmv, setGmv] = useState(2553.6)
  const [adSpend, setAdSpend] = useState(480)

  const variantMap = Object.fromEntries(variants.map((v) => [v.id, v]))
  const accMap = Object.fromEntries(accounts.map((a) => [a.id, a.name]))
  const completedVideos = variants.filter((v) => v.renderStatus === 'completed')

  const handleDownloadSampleCsv = () => {
    const sampleRows = completedVideos.slice(0, 2)
    const lines = [
      '视频标题,对账码,播放量,3秒停留率,完播率,点击量,成交订单,成交金额,投流消耗',
      ...(sampleRows.length > 0
        ? sampleRows.map(
            (v, idx) =>
              `${v.publishCaption.replace(/,/g, ' ')},${v.trackingCode},${52000 - idx * 14000},${47.5 - idx * 6.2},${29.4 - idx * 5.1},${2400 - idx * 700},${128 - idx * 45},${5107.2 - idx * 1800},${780 - idx * 200}`,
          )
        : ['示例爆款视频 [MF-DEMO],MF-DEMO,48000,46.2,28.5,2100,115,4588.5,720']),
    ]
    const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'merchFlow_platform_report_sample.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="space-y-4">
      {/* 紧凑单行报表对账操作条 */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e4e4de] bg-white px-4 py-2.5">
        <div className="text-xs text-[#62625d]">
          拖入百应 / 千川 / 创作者中心原始 CSV，自动按短码{' '}
          <code className="rounded bg-[#f5f5f2] px-1 py-0.5 font-mono text-[#141413]">MF-XXXX</code>{' '}
          回绑具体 Video ID（已归因 <strong className="numTabular text-[#141413]">{performances.length}</strong> 条）
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadSampleCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-white px-3 py-1.5 text-xs font-medium text-[#62625d] hover:bg-[#f5f5f2]"
          >
            <Download className="h-3.5 w-3.5" />
            CSV 模板
          </button>

          <input
            ref={csvInputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                onImportCsv(f)
                e.target.value = ''
              }
            }}
          />
          <button
            type="button"
            disabled={importingCsv}
            onClick={() => csvInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
          >
            <Upload className="h-3.5 w-3.5 text-[#fb923c]" />
            {importingCsv ? '对账解析中...' : '导入平台 CSV 对账'}
          </button>

          <button
            type="button"
            onClick={() => {
              if (!selectedVideoId && completedVideos[0]) {
                setSelectedVideoId(completedVideos[0].id)
              }
              setShowManual((v) => !v)
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c]"
          >
            <Plus className="h-3.5 w-3.5" />
            单条回填
          </button>
        </div>
      </div>

      {/* 升级 ④：单视频真实归因 → 爆款基因胜率看板（自动反哺下一批混剪） */}
      {winningGenes && (
        <section className="rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#ea580c]" />
              <h3 className="text-sm font-bold text-[#141413]">
                单视频高转化基因胜率反哺闭环（已聚合 {winningGenes.totalAttributedSamples} 条实盘归因）
              </h3>
            </div>
            <span className="rounded-full bg-[#141413] px-2.5 py-0.5 text-[11px] font-semibold text-[#fb923c]">
              矩阵出片自动优先注入
            </span>
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">{winningGenes.promptInjectionSummary}</p>

          {winningGenes.totalAttributedSamples > 0 && (
            <div className="mt-3 grid grid-cols-1 gap-3 md:grid-cols-3">
              <div className="rounded-xl border border-[#e4e4df] bg-white p-3 text-xs">
                <div className="font-semibold text-[#62625d]">版式胜率排行 (按均 ROI)</div>
                <div className="mt-2 space-y-1.5">
                  {winningGenes.templateRanking.slice(0, 3).map((t) => (
                    <div key={t.templateId} className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#141413]">{t.templateId}</span>
                      <span className="numTabular text-[#15803d]">
                        ROI {t.avgRoi} · 3s {t.avgHook3s}%
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-[#e4e4df] bg-white p-3 text-xs">
                <div className="font-semibold text-[#62625d]">音色胜率排行</div>
                <div className="mt-2 space-y-1.5">
                  {winningGenes.voiceRanking.slice(0, 3).map((v) => (
                    <div key={v.voiceLabel} className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-[#141413]">{v.voiceLabel}</span>
                      <span className="numTabular shrink-0 text-[#ea580c]">
                        ROI {v.avgRoi} ({v.sampleCount}条)
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-[#e4e4df] bg-white p-3 text-xs">
                <div className="font-semibold text-[#62625d]">高停留黄金 Hook 样本</div>
                <div className="mt-2 space-y-1.5">
                  {winningGenes.topHooks.slice(0, 2).map((h) => (
                    <div key={h.videoVariantId} className="rounded-lg bg-[#fafaf8] p-1.5 text-[11px]">
                      <div className="line-clamp-2 text-[#141413]">「{h.hookNarration}」</div>
                      <div className="numTabular mt-0.5 text-[10px] text-[#ea580c]">
                        {h.trackingCode} · ROI {h.roi} · 3s停留 {h.hookRetention3s}%
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </section>
      )}

      {/* 手动快速回填表单 */}
      {showManual && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const vid = selectedVideoId || completedVideos[0]?.id
            if (!vid) return
            onRecordPerformance({
              videoVariantId: vid,
              impressions,
              hookRetention3s: hook3s,
              completionRate: completion,
              clicks: Math.round(impressions * 0.045),
              orders,
              gmv,
              adSpend,
            })
            setShowManual(false)
          }}
          className="space-y-3 rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-4 text-xs"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <label className="block sm:col-span-2">
              <span className="mb-1 block font-semibold text-[#141413]">关联具体成片</span>
              <select
                required
                value={selectedVideoId}
                onChange={(e) => setSelectedVideoId(e.target.value)}
                className="merchFieldInput text-xs"
              >
                {completedVideos.map((v) => (
                  <option key={v.id} value={v.id}>
                    [{v.trackingCode}] {v.title}（{accMap[v.accountId] ?? '未知号'}）
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block font-medium text-[#62625d]">播放量</span>
              <input
                type="number"
                value={impressions}
                onChange={(e) => setImpressions(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <label className="block">
              <span className="mb-1 block text-[#62625d]">3s 停留率 (%)</span>
              <input
                type="number"
                step="0.1"
                value={hook3s}
                onChange={(e) => setHook3s(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">完播率 (%)</span>
              <input
                type="number"
                step="0.1"
                value={completion}
                onChange={(e) => setCompletion(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">成交单</span>
              <input
                type="number"
                value={orders}
                onChange={(e) => setOrders(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">GMV (¥)</span>
              <input
                type="number"
                step="0.1"
                value={gmv}
                onChange={(e) => setGmv(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">消耗 (¥)</span>
              <input
                type="number"
                step="0.1"
                value={adSpend}
                onChange={(e) => setAdSpend(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowManual(false)}
              className="rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs text-[#62625d]"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={completedVideos.length === 0}
              className="rounded-lg bg-[#ea580c] px-4 py-1.5 text-xs font-semibold text-white"
            >
              保存并计算单视频 ROI
            </button>
          </div>
        </form>
      )}

      {/* 语义化响应式单视频复盘表 */}
      <div tabIndex={0} role="region" aria-labelledby={tableCaptionId} className="tableWrapper">
        <table className="merchTable">
          <caption id={tableCaptionId}>
            单视频真实归因台账（共 {performances.length} 条，按单视频 ROI 倒序）
          </caption>
          <thead>
            <tr>
              <th scope="col">视频编号与标题</th>
              <th scope="col">归属账号</th>
              <th scope="col">播放 / 3s停留 / 完播</th>
              <th scope="col">成交单 / GMV</th>
              <th scope="col">单视频 ROI</th>
              <th scope="col">爆款追裂</th>
            </tr>
          </thead>
          <tbody>
            {performances.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-10 text-center text-xs text-[#62625d]">
                  尚无回流单视频效果数据。可点击右上角「单条快速回填」或「下载对账 CSV 模板」后原样拖拽导入。
                </td>
              </tr>
            ) : (
              performances.map((rec) => {
                const vid = variantMap[rec.videoVariantId]
                const isHot = rec.roi >= 3.5 || rec.hookRetention3s >= 40
                return (
                  <tr key={rec.id}>
                    <th scope="row" className="min-w-[230px]">
                      <div className="flex items-center gap-2.5">
                        {vid?.coverUrl ? (
                          <img
                            src={vid.coverUrl}
                            alt={vid.title}
                            className="h-12 w-8 shrink-0 rounded object-cover border border-[#e4e4df]"
                          />
                        ) : (
                          <div className="h-12 w-8 shrink-0 rounded bg-[#efefeb]" />
                        )}
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] text-[#fb923c]">
                              {vid?.trackingCode ?? rec.videoVariantId.slice(0, 8)}
                            </span>
                            <span className="text-xs font-semibold text-[#141413]">
                              {vid?.title ?? '未知视频'}
                            </span>
                          </div>
                          <div className="mt-0.5 text-[11px] font-normal text-[#62625d]">
                            来源：{rec.sourceLabel} · {rec.recordedDate}
                          </div>
                        </div>
                      </div>
                    </th>
                    <td data-label="归属账号" className="whitespace-nowrap text-xs text-[#141413]">
                      {vid ? (accMap[vid.accountId] ?? '-') : '-'}
                    </td>
                    <td data-label="播放 / 3s停留 / 完播" className="numTabular whitespace-nowrap text-xs">
                      <div className="font-semibold text-[#141413]">
                        {rec.impressions.toLocaleString()} 播放
                      </div>
                      <div className="text-[11px] text-[#62625d]">
                        3s停留 {rec.hookRetention3s}% · 完播 {rec.completionRate}%
                      </div>
                    </td>
                    <td data-label="成交单 / GMV" className="numTabular whitespace-nowrap text-xs">
                      <div className="font-semibold text-[#141413]">{rec.orders} 单</div>
                      <div className="text-[11px] text-[#62625d]">
                        ¥{rec.gmv.toLocaleString()}（耗 ¥{rec.adSpend}）
                      </div>
                    </td>
                    <td data-label="单视频 ROI" className="numTabular whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${
                          isHot
                            ? 'bg-[#dcfce7] text-[#15803d]'
                            : 'bg-[#efefeb] text-[#62625d]'
                        }`}
                      >
                        {isHot && <Flame className="h-3 w-3" />}
                        {rec.roi.toFixed(2)}
                      </span>
                    </td>
                    <td data-label="爆款追裂" className="whitespace-nowrap">
                      <button
                        type="button"
                        disabled={forkingId === rec.videoVariantId}
                        onClick={() => onForkWinner(rec.videoVariantId)}
                        className="rounded-lg bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                      >
                        {forkingId === rec.videoVariantId ? '追裂中...' : '一键追裂 3 条'}
                      </button>
                    </td>
                  </tr>
                )
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
