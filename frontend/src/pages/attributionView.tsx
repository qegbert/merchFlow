/** V2/V3.1 页面 05：单视频严谨归因复盘（ROAS 口径 + 三段式 CSV 预览/确认/撤销 + 单变量实验观察报告 + 爆款追裂） */

import { useEffect, useId, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Flame,
  FlaskConical,
  Plus,
  RotateCcw,
  Sparkles,
  Upload,
} from 'lucide-react'
import { v2Api } from '../api/v2Api'
import type {
  AccountProfileItem,
  AttributionSummaryMetrics,
  ExperimentGroupItem,
  ExperimentReportResult,
  ImportBatchPreviewResult,
  ImportBatchSummaryItem,
  VideoPerformanceItem,
  VideoVariantItem,
  WinningGeneInsights,
} from '../types/v2Types'

interface AttributionViewProps {
  variants: VideoVariantItem[]
  accounts: AccountProfileItem[]
  performances: VideoPerformanceItem[]
  summary: AttributionSummaryMetrics | undefined
  winningGenes: WinningGeneInsights | undefined
  includeDemo: boolean
  onToggleIncludeDemo: (next: boolean) => void
  forkingId: string | null
  onRecordPerformance: (payload: {
    videoVariantId: string
    recordedDate?: string
    impressions: number
    hookRetention3s: number
    completionRate: number
    clicks: number
    orders: number
    gmv: number
    adSpend: number | null
    spendMissing?: boolean
  }) => void
  onForkWinner: (videoVariantId: string) => void
  onDataChanged: () => void
  onNotify?: (msg: string) => void
}

const ROW_STATUS_BADGE: Record<string, { label: string; cls: string }> = {
  readyNew: { label: '可新增', cls: 'bg-[#dcfce7] text-[#15803d]' },
  readyUpdate: { label: '修订更新', cls: 'bg-[#e0f2fe] text-[#0369a1]' },
  duplicate: { label: '重复跳过', cls: 'bg-[#f4f4f5] text-[#52525b]' },
  manualRequired: { label: '需人工核对', cls: 'bg-[#fef3c7] text-[#92400e]' },
  invalid: { label: '校验拦截', cls: 'bg-[#fee2e2] text-[#b91c1c]' },
}

export function AttributionView({
  variants,
  accounts,
  performances,
  summary,
  winningGenes,
  includeDemo,
  onToggleIncludeDemo,
  forkingId,
  onRecordPerformance,
  onForkWinner,
  onDataChanged,
  onNotify,
}: AttributionViewProps) {
  const csvInputRef = useRef<HTMLInputElement>(null)
  const tableCaptionId = useId()

  // 手动回填状态
  const [showManual, setShowManual] = useState(false)
  const [selectedVideoId, setSelectedVideoId] = useState('')
  const [recordedDate, setRecordedDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [impressions, setImpressions] = useState(32000)
  const [hook3s, setHook3s] = useState(46.5)
  const [completion, setCompletion] = useState(28.2)
  const [orders, setOrders] = useState(64)
  const [gmv, setGmv] = useState(2553.6)
  const [adSpendText, setAdSpendText] = useState('480')

  // V3.1 三段式 CSV 预览 / 确认 / 撤销状态
  const [importPlatform, setImportPlatform] = useState('douyin')
  const [importAccountId, setImportAccountId] = useState('')
  const [previewingCsv, setPreviewingCsv] = useState(false)
  const [committingBatch, setCommittingBatch] = useState(false)
  const [undoingBatchId, setUndoingBatchId] = useState<string | null>(null)
  const [previewBatch, setPreviewBatch] = useState<ImportBatchPreviewResult | null>(null)
  const [manualChoices, setManualChoices] = useState<Record<string, string>>({})
  const [importBatches, setImportBatches] = useState<ImportBatchSummaryItem[]>([])

  // V3.1 单变量对照实验观察报告
  const [experiments, setExperiments] = useState<ExperimentGroupItem[]>([])
  const [activeExpId, setActiveExpId] = useState('')
  const [expReport, setExpReport] = useState<ExperimentReportResult | null>(null)

  const variantMap = Object.fromEntries(variants.map((v) => [v.id, v]))
  const accMap = Object.fromEntries(accounts.map((a) => [a.id, a.name]))
  const completedVideos = variants.filter((v) => v.renderStatus === 'completed')

  const reloadMeta = async () => {
    try {
      const [batches, exps] = await Promise.all([
        v2Api.listAttributionImportBatches(),
        v2Api.listExperiments(),
      ])
      setImportBatches(batches)
      setExperiments(exps)
      if (!activeExpId && exps[0]) {
        setActiveExpId(exps[0].id)
      }
    } catch {
      // 忽略首次加载错误
    }
  }

  useEffect(() => {
    void reloadMeta()
  }, [performances.length, variants.length])

  useEffect(() => {
    if (!activeExpId) {
      setExpReport(null)
      return
    }
    let cancelled = false
    v2Api
      .getExperimentReport(activeExpId)
      .then((res) => {
        if (!cancelled) setExpReport(res)
      })
      .catch(() => {
        if (!cancelled) setExpReport(null)
      })
    return () => {
      cancelled = true
    }
  }, [activeExpId, performances.length])

  const handleDownloadSampleCsv = () => {
    const today = new Date().toISOString().slice(0, 10)
    const sampleRows = completedVideos.slice(0, 2)
    const lines = [
      '统计日期,平台作品ID,视频ID,对账码,视频标题,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗',
      ...(sampleRows.length > 0
        ? sampleRows.map(
            (v, idx) =>
              `${today},,${v.id},${v.trackingCode},${v.publishCaption.replace(/,/g, ' ')},${1200 - idx * 300},${46.5 - idx * 4.5},${28.4 - idx * 3.1},${120 - idx * 30},${12 - idx * 4},${idx === 0 ? 800 : 100},${idx === 0 ? 200 : 100}`,
          )
        : [`${today},,,MF-DEMO,示例单日明细 [MF-DEMO],1200,46.5%,28.4%,120,12,800,200`]),
    ]
    const blob = new Blob(['\uFEFF' + lines.join('\n')], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `merchFlow_daily_template_${today}.csv`
    link.click()
    URL.revokeObjectURL(url)
  }

  const handlePreviewFile = async (file: File) => {
    setPreviewingCsv(true)
    try {
      const res = await v2Api.previewAttributionCsv({
        file,
        platform: importPlatform,
        accountId: importAccountId,
        sourceLabel: `CSV预览(${file.name})`,
        isDemo: includeDemo,
      })
      setPreviewBatch(res)
      const initChoices: Record<string, string> = {}
      res.rows.forEach((r) => {
        if (r.rowStatus === 'manualRequired' && r.candidateVariantIds.length === 1) {
          initChoices[r.id] = r.candidateVariantIds[0]
        }
      })
      setManualChoices(initChoices)
      onNotify?.(`预览完成：新增 ${res.newCount}、修订 ${res.updateCount}、重复 ${res.duplicateCount}、需核对 ${res.manualCount}、拦截 ${res.invalidCount}（尚未写入正式表）`)
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : 'CSV 预览解析失败')
    } finally {
      setPreviewingCsv(false)
    }
  }

  const handleCommitPreview = async () => {
    if (!previewBatch) return
    setCommittingBatch(true)
    try {
      const resolutions = previewBatch.rows
        .filter((r) => r.rowStatus === 'manualRequired')
        .map((r) => {
          const picked = manualChoices[r.id]
          return picked
            ? { rowId: r.id, action: 'commit' as const, selectedVariantId: picked }
            : { rowId: r.id, action: 'skip' as const }
        })
      const res = await v2Api.commitAttributionBatch(previewBatch.batchId, {
        idempotencyKey: `ui_${previewBatch.batchId}`,
        allowUpdates: true,
        resolutions,
      })
      onNotify?.(
        res.alreadyCommitted
          ? '该批次已提交过，幂等拦截未重复写入'
          : `确认写入完成：新增 ${res.insertedCount} 条、修订 ${res.updatedCount} 条、跳过重复 ${res.skippedCount} 条`,
      )
      setPreviewBatch(null)
      setManualChoices({})
      onDataChanged()
      await reloadMeta()
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : '提交导入批次失败')
    } finally {
      setCommittingBatch(false)
    }
  }

  const handleUndoBatch = async (batchId: string) => {
    setUndoingBatchId(batchId)
    try {
      const res = await v2Api.undoAttributionBatch(batchId)
      const conflictHint =
        res.conflictRows.length > 0 ? `；另有 ${res.conflictRows.length} 行因被后续批次修订已受保护未覆盖` : ''
      onNotify?.(`已撤销批次 ${batchId}：删除 ${res.deletedCount} 条新增，恢复 ${res.restoredCount} 条历史快照${conflictHint}`)
      onDataChanged()
      await reloadMeta()
    } catch (err) {
      onNotify?.(err instanceof Error ? err.message : '撤销批次失败')
    } finally {
      setUndoingBatchId(null)
    }
  }

  return (
    <div className="space-y-4">
      {/* V3.1 D2：严谨 ROAS 汇总看板（总有效 GMV ÷ 总有效消耗，隔离演示与无投放） */}
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-5">
        <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
          <div className="text-[11px] font-medium text-[#62625d]">付费汇总 ROAS</div>
          <div className="numTabular mt-1.5 text-2xl font-bold text-[#15803d]">
            {summary?.aggregateRoas != null ? summary.aggregateRoas.toFixed(2) : '—'}
          </div>
          <div className="mt-1 text-[10px] text-[#62625d]">
            {summary?.aggregateRoasReason ?? '按总付费GMV ÷ 总有效消耗'}
          </div>
        </div>
        <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
          <div className="text-[11px] font-medium text-[#62625d]">总成交金额 (GMV)</div>
          <div className="numTabular mt-1.5 text-2xl font-bold text-[#141413]">
            ¥{(summary?.totalGmv ?? 0).toLocaleString()}
          </div>
          <div className="mt-1 text-[10px] text-[#62625d]">
            含有效付费 ¥{(summary?.paidGmv ?? 0).toLocaleString()}
          </div>
        </div>
        <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
          <div className="text-[11px] font-medium text-[#62625d]">有效投放总消耗</div>
          <div className="numTabular mt-1.5 text-2xl font-bold text-[#141413]">
            ¥{(summary?.totalAdSpend ?? 0).toLocaleString()}
          </div>
          <div className="mt-1 text-[10px] text-[#62625d]">
            付费 {summary?.paidRecords ?? 0} 条 · 无投放 {summary?.organicRecords ?? 0} · 缺消耗 {summary?.missingSpendRecords ?? 0}
          </div>
        </div>
        <div className="rounded-2xl border border-[#e4e4de] bg-white p-4">
          <div className="text-[11px] font-medium text-[#62625d]">总订单 / 均 3s 留存</div>
          <div className="numTabular mt-1.5 text-2xl font-bold text-[#141413]">
            {summary?.totalOrders ?? 0} 单
          </div>
          <div className="mt-1 text-[10px] text-[#62625d]">
            均 3s 停留 {summary?.avgHook3s != null ? `${summary.avgHook3s}%` : '暂无'}
          </div>
        </div>
        <div className="rounded-2xl border border-[#e4e4de] bg-[#fafaf8] p-4">
          <div className="text-[11px] font-medium text-[#62625d]">数据范围与隔离</div>
          <label className="mt-2 flex cursor-pointer items-center gap-2 text-xs font-semibold text-[#141413]">
            <input
              type="checkbox"
              checked={includeDemo}
              onChange={(e) => onToggleIncludeDemo(e.target.checked)}
              className="accent-[#ea580c]"
            />
            包含演示隔离记录 ({summary?.demoRecordCount ?? 0})
          </label>
          <div className="mt-1 text-[10px] text-[#62625d]">
            默认已隔离演示数据，不污染正式排行
          </div>
        </div>
      </section>

      {/* D3–D5：严谨单日 CSV 预览导入操作条 */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e4e4de] bg-white px-4 py-2.5">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-[#141413]">单日明细对账：</span>
          <select
            value={importPlatform}
            onChange={(e) => setImportPlatform(e.target.value)}
            className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-2 py-1 text-xs"
          >
            <option value="douyin">抖音 / 巨量千川</option>
            <option value="xiaohongshu">小红书</option>
            <option value="kuaishou">快手</option>
          </select>
          <select
            value={importAccountId}
            onChange={(e) => setImportAccountId(e.target.value)}
            className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-2 py-1 text-xs"
          >
            <option value="">不限账号（按视频归属自动识别）</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
                {a.isDemo === 1 ? '（演示）' : ''}
              </option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={handleDownloadSampleCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-white px-3 py-1.5 text-xs font-medium text-[#62625d] hover:bg-[#f5f5f2]"
          >
            <Download className="h-3.5 w-3.5" />
            单日 CSV 模板
          </button>

          <input
            ref={csvInputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) {
                void handlePreviewFile(f)
                e.target.value = ''
              }
            }}
          />
          <button
            type="button"
            disabled={previewingCsv}
            onClick={() => csvInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5 text-[#fb923c]" />
            {previewingCsv ? '正在校验预览...' : '导入 CSV 并先预览核对'}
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

      {/* D3 预览核对面板（确认写入前绝不改动正式表） */}
      {previewBatch && (
        <section className="space-y-3 rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2 font-bold text-[#141413]">
                <AlertTriangle className="h-4 w-4 text-[#ea580c]" />
                导入预览（批次 {previewBatch.batchId} · 尚未写入正式经营数据）
              </div>
              <div className="mt-1 flex flex-wrap gap-2 text-[11px]">
                <span className="rounded bg-[#dcfce7] px-2 py-0.5 font-semibold text-[#15803d]">
                  可新增 {previewBatch.newCount}
                </span>
                <span className="rounded bg-[#e0f2fe] px-2 py-0.5 font-semibold text-[#0369a1]">
                  修订更新 {previewBatch.updateCount}
                </span>
                <span className="rounded bg-[#f4f4f5] px-2 py-0.5 font-semibold text-[#52525b]">
                  重复跳过 {previewBatch.duplicateCount}
                </span>
                <span className="rounded bg-[#fef3c7] px-2 py-0.5 font-semibold text-[#92400e]">
                  需人工核对 {previewBatch.manualCount}
                </span>
                <span className="rounded bg-[#fee2e2] px-2 py-0.5 font-semibold text-[#b91c1c]">
                  校验拦截 {previewBatch.invalidCount}
                </span>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPreviewBatch(null)}
                className="rounded-lg border border-[#e4e4de] bg-white px-3 py-1.5 font-medium text-[#62625d]"
              >
                取消不写入
              </button>
              <button
                type="button"
                disabled={committingBatch}
                onClick={() => void handleCommitPreview()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#15803d] px-4 py-1.5 font-semibold text-white hover:bg-[#166534] disabled:opacity-50"
              >
                <CheckCircle2 className="h-3.5 w-3.5" />
                {committingBatch ? '事务提交中...' : '确认写入正式台账'}
              </button>
            </div>
          </div>

          <div className="max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {previewBatch.rows.map((row) => {
              const badge = ROW_STATUS_BADGE[row.rowStatus] ?? ROW_STATUS_BADGE.invalid
              const diffEntries = Object.entries(row.diffSummary || {})
              return (
                <div
                  key={row.id}
                  className="rounded-xl border border-[#e4e4de] bg-white p-2.5 text-[11px]"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-[#62625d]">#{row.rowNumber}</span>
                      <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${badge.cls}`}>
                        {badge.label}
                      </span>
                      <span className="font-mono text-[#141413]">{row.recordedDate || '缺日期'}</span>
                      <span className="text-[#62625d]">{row.errorDetail || row.matchReason}</span>
                    </div>
                    {row.parsedMetrics?.gmv !== undefined && (
                      <span className="numTabular font-semibold text-[#141413]">
                        GMV ¥{row.parsedMetrics.gmv} · 耗{' '}
                        {row.parsedMetrics.spendMissing ? '缺失' : `¥${row.parsedMetrics.adSpend}`} ·{' '}
                        {row.parsedMetrics.roas != null
                          ? `ROAS ${row.parsedMetrics.roas}`
                          : row.parsedMetrics.roasReason}
                      </span>
                    )}
                  </div>

                  {diffEntries.length > 0 && (
                    <div className="mt-1.5 flex flex-wrap gap-2 text-[10px] text-[#0369a1]">
                      {diffEntries.map(([k, d]) => (
                        <span key={k} className="rounded bg-[#e0f2fe] px-1.5 py-0.5 font-mono">
                          {k}: {d.before} → {d.after}
                        </span>
                      ))}
                    </div>
                  )}

                  {row.rowStatus === 'manualRequired' && (
                    <div className="mt-2 flex flex-wrap items-center gap-2">
                      <span className="text-[10px] font-semibold text-[#92400e]">人工指定归属版本：</span>
                      <select
                        value={manualChoices[row.id] ?? ''}
                        onChange={(e) =>
                          setManualChoices((prev) => ({ ...prev, [row.id]: e.target.value }))
                        }
                        className="rounded border border-[#fed7aa] bg-[#fffaf5] px-2 py-1 text-[11px]"
                      >
                        <option value="">跳过本行（不入账）</option>
                        {(row.candidateVariantIds.length > 0
                          ? row.candidateVariantIds
                          : completedVideos.slice(0, 10).map((v) => v.id)
                        ).map((vid) => {
                          const v = variantMap[vid]
                          return (
                            <option key={vid} value={vid}>
                              {v ? `[${v.trackingCode}] ${v.title}` : vid}
                            </option>
                          )
                        })}
                      </select>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* V3.1 单变量对照实验观察报告 */}
      {experiments.length > 0 && (
        <section className="rounded-2xl border border-[#e4e4de] bg-white p-4 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <FlaskConical className="h-4 w-4 text-[#ea580c]" />
              <h3 className="text-sm font-bold text-[#141413]">单变量对照实验观察报告</h3>
            </div>
            <select
              value={activeExpId}
              onChange={(e) => setActiveExpId(e.target.value)}
              className="rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-2.5 py-1 text-xs"
            >
              {experiments.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.name}（{e.variants.length} 版{e.isDemo === 1 ? ' · 演示' : ''}）
                </option>
              ))}
            </select>
          </div>

          {expReport && (
            <div className="mt-3 space-y-2.5">
              <div className="rounded-lg border border-[#fde68a] bg-[#fffbeb] px-3 py-2 text-[11px] text-[#92400e]">
                {expReport.caveats.map((c, idx) => (
                  <div key={idx}>• {c}</div>
                ))}
              </div>
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                {expReport.variants.map((item) => (
                  <div
                    key={item.videoVariantId}
                    className="rounded-xl border border-[#e4e4de] bg-[#fafaf8] p-3"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className="font-bold text-[#141413]">{item.experimentLabel}</span>
                      <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] text-[#fb923c]">
                        {item.trackingCode}
                      </span>
                    </div>
                    <div className="numTabular mt-2 grid grid-cols-2 gap-1.5 text-[11px]">
                      <div>起播：{item.impressions.toLocaleString()}</div>
                      <div>3s 留存：{item.hookRetention3s != null ? `${item.hookRetention3s}%` : '—'}</div>
                      <div>成交：{item.orders} 单 / ¥{item.gmv}</div>
                      <div className="font-semibold text-[#15803d]">
                        {item.roas != null ? `ROAS ${item.roas}` : item.roasReason}
                      </div>
                    </div>
                    <div className="mt-1.5 font-mono text-[10px] text-[#62625d]">
                      v{item.versionNumber} · 摘要 {(item.contentDigest || '-').slice(0, 10)} ·{' '}
                      {item.sampleSufficient ? '样本达标' : '样本不足待补观察'}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {/* 历史导入批次与安全撤销 */}
      {importBatches.length > 0 && (
        <section className="rounded-2xl border border-[#e4e4de] bg-white p-4 text-xs">
          <div className="mb-2 font-bold text-[#141413]">历史 CSV 导入批次与安全撤销</div>
          <div className="space-y-1.5">
            {importBatches.slice(0, 5).map((b) => (
              <div
                key={b.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-2 text-[11px]"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-semibold text-[#141413]">{b.id}</span>
                  <span className="text-[#62625d]">{b.sourceLabel}</span>
                  <span className="rounded bg-white px-1.5 py-0.5 border border-[#e4e4de]">
                    状态：{b.status === 'committed' ? '已写入' : b.status === 'undone' ? '已撤销' : '仅预览'}
                  </span>
                  <span className="numTabular text-[#62625d]">
                    共 {b.totalRows} 行（新 {b.newCount} / 改 {b.updateCount} / 复 {b.duplicateCount} / 拦 {b.invalidCount}）
                  </span>
                </div>
                {b.status === 'committed' && (
                  <button
                    type="button"
                    disabled={undoingBatchId === b.id}
                    onClick={() => void handleUndoBatch(b.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] bg-[#fef2f2] px-2.5 py-1 text-[11px] font-semibold text-[#b91c1c] hover:bg-[#fee2e2] disabled:opacity-50"
                  >
                    <RotateCcw className="h-3 w-3" />
                    {undoingBatchId === b.id ? '撤销中...' : '撤销本批写入'}
                  </button>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 正式归因爆款基因胜率看板 */}
      {winningGenes && (
        <section className="rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#ea580c]" />
              <h3 className="text-sm font-bold text-[#141413]">
                单视频高转化基因胜率反哺（聚合 {winningGenes.totalAttributedSamples} 条正式归因）
              </h3>
            </div>
            <span className="rounded-full bg-[#141413] px-2.5 py-0.5 text-[11px] font-semibold text-[#fb923c]">
              严格按总付费成交 ÷ 总有效消耗聚合
            </span>
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">{winningGenes.promptInjectionSummary}</p>
        </section>
      )}

      {/* 手动单条回填表单（区分 0 消耗无投放与空白缺消耗） */}
      {showManual && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            const vid = selectedVideoId || completedVideos[0]?.id
            if (!vid) return
            const trimmedSpend = adSpendText.trim()
            const isMissing = trimmedSpend === ''
            onRecordPerformance({
              videoVariantId: vid,
              recordedDate,
              impressions,
              hookRetention3s: hook3s,
              completionRate: completion,
              clicks: Math.round(impressions * 0.045),
              orders,
              gmv,
              adSpend: isMissing ? null : Number(trimmedSpend),
              spendMissing: isMissing,
            })
            setShowManual(false)
          }}
          className="space-y-3 rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-4 text-xs"
        >
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
            <label className="block sm:col-span-2">
              <span className="mb-1 block font-semibold text-[#141413]">关联具体成片</span>
              <select
                required
                value={selectedVideoId}
                onChange={(e) => setSelectedVideoId(e.target.value)}
                className="merchFieldInput bg-white text-xs"
              >
                {completedVideos.map((v) => (
                  <option key={v.id} value={v.id}>
                    [{v.trackingCode}] {v.title}（{accMap[v.accountId] ?? '未知号'}）
                  </option>
                ))}
              </select>
            </label>
            <label className="block">
              <span className="mb-1 block font-medium text-[#62625d]">统计日期（单日）</span>
              <input
                type="date"
                required
                value={recordedDate}
                onChange={(e) => setRecordedDate(e.target.value)}
                className="merchFieldInput bg-white text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block font-medium text-[#62625d]">播放量</span>
              <input
                type="number"
                value={impressions}
                onChange={(e) => setImpressions(Number(e.target.value))}
                className="merchFieldInput numTabular bg-white text-xs"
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
                className="merchFieldInput numTabular bg-white text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">完播率 (%)</span>
              <input
                type="number"
                step="0.1"
                value={completion}
                onChange={(e) => setCompletion(Number(e.target.value))}
                className="merchFieldInput numTabular bg-white text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">成交单</span>
              <input
                type="number"
                value={orders}
                onChange={(e) => setOrders(Number(e.target.value))}
                className="merchFieldInput numTabular bg-white text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">GMV (¥)</span>
              <input
                type="number"
                step="0.1"
                value={gmv}
                onChange={(e) => setGmv(Number(e.target.value))}
                className="merchFieldInput numTabular bg-white text-xs"
              />
            </label>
            <label className="block">
              <span className="mb-1 block text-[#62625d]">广告消耗 (¥，留空=缺消耗)</span>
              <input
                type="text"
                value={adSpendText}
                onChange={(e) => setAdSpendText(e.target.value)}
                placeholder="0=无投放，留空=缺消耗"
                className="merchFieldInput numTabular bg-white text-xs"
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
              保存单日台账并计算 ROAS
            </button>
          </div>
        </form>
      )}

      {/* 语义化响应式单视频复盘表（展示严谨 ROAS + 匹配依据） */}
      <div tabIndex={0} role="region" aria-labelledby={tableCaptionId} className="tableWrapper">
        <table className="merchTable">
          <caption id={tableCaptionId}>
            单视频单日归因台账（共 {performances.length} 条，有效付费 ROAS 排前，无投放与缺消耗保留成交额单列原因）
          </caption>
          <thead>
            <tr>
              <th scope="col">视频编号与匹配依据</th>
              <th scope="col">归属账号</th>
              <th scope="col">播放 / 3s停留 / 完播</th>
              <th scope="col">成交单 / GMV / 消耗</th>
              <th scope="col">广告投产比 ROAS</th>
              <th scope="col">爆款追裂</th>
            </tr>
          </thead>
          <tbody>
            {performances.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-10 text-center text-xs text-[#62625d]">
                  尚无正式归因记录。点击上方「导入 CSV 并先预览核对」或「单条回填」录入单日经营数据。
                </td>
              </tr>
            ) : (
              performances.map((rec) => {
                const vid = variantMap[rec.videoVariantId]
                const hasValidRoas = rec.roas != null && (rec.spendMissing ?? 0) === 0 && rec.adSpend > 0
                const isHot = (hasValidRoas && (rec.roas ?? 0) >= 3.5) || rec.hookRetention3s >= 40
                return (
                  <tr key={rec.id}>
                    <th scope="row" className="min-w-[240px]">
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
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] text-[#fb923c]">
                              {vid?.trackingCode ?? rec.videoVariantId.slice(0, 8)}
                            </span>
                            {rec.isDemo === 1 && (
                              <span className="rounded bg-[#fef3c7] px-1.5 py-0.5 text-[10px] font-semibold text-[#92400e]">
                                演示
                              </span>
                            )}
                            <span className="text-xs font-semibold text-[#141413]">
                              {vid?.title ?? '未知视频'}
                            </span>
                          </div>
                          <div className="mt-0.5 text-[11px] font-normal text-[#62625d]">
                            {rec.recordedDate || '历史记录'} · {rec.matchEvidence || rec.sourceLabel}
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
                    <td data-label="成交单 / GMV / 消耗" className="numTabular whitespace-nowrap text-xs">
                      <div className="font-semibold text-[#141413]">{rec.orders} 单 · ¥{rec.gmv.toLocaleString()}</div>
                      <div className="text-[11px] text-[#62625d]">
                        {(rec.spendMissing ?? 0) === 1 ? '消耗：缺失' : `消耗：¥${rec.adSpend}`}
                      </div>
                    </td>
                    <td data-label="广告投产比 ROAS" className="numTabular whitespace-nowrap">
                      {hasValidRoas ? (
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-bold ${
                            isHot ? 'bg-[#dcfce7] text-[#15803d]' : 'bg-[#efefeb] text-[#62625d]'
                          }`}
                        >
                          {isHot && <Flame className="h-3 w-3" />}
                          {rec.roas?.toFixed(2)}
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-[#fef3c7] px-2.5 py-0.5 text-[11px] font-semibold text-[#92400e]">
                          {rec.roasReason || ((rec.spendMissing ?? 0) === 1 ? '缺消耗' : '无投放')}
                        </span>
                      )}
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
