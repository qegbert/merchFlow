/** 05 投流策略与数据反馈闭环视图：IF-THEN 策略规则引擎 + Thompson Sampling（MAB）离线回测对比 */

import { useEffect, useId, useRef, useState } from 'react'
import { ArrowUpRight, Dna, Download, Play, Plus, ShieldAlert, Sparkles, Trash2, TrendingUp, Upload } from 'lucide-react'
import type {
  PerformanceRecordItem,
  StrategyRuleItem,
  StrategySimulateResult,
  WinningGeneProfile,
} from '../types/merchFlowTypes'

interface StrategyFeedbackViewProps {
  rules: StrategyRuleItem[]
  simulation: StrategySimulateResult | undefined
  performanceRecords: PerformanceRecordItem[]
  geneProfile: WinningGeneProfile | undefined
  simulating: boolean
  onRunSimulation: (payload: {
    dailyBudget: number
    days: number
    targetRoi: number
    enableMabAllocation: boolean
    seed: number
  }) => void
  onToggleRule: (ruleId: string) => void
  onCreateRule: (payload: {
    name: string
    ruleType: 'stopLoss' | 'scaleUp' | 'budgetCap'
    enabled: boolean
    minSpend: number
    roiThreshold: number
    minOrders: number
    budgetAdjustPercent: number
    description: string
  }) => void
  onDeleteRule: (ruleId: string) => void
  onImportMetricsCsv: (file: File) => void
  onApplyFeedbackToLab: () => void
}

const SAMPLE_METRICS_CSV = `商品名称,风格,模板,爆款钩子,曝光,点击,成交单,成交额,消耗
无线便携榨汁杯,痛点反转,commerceHighlightV1,还在手洗大榨汁机？40秒现榨一键自清洁！,52000,2480,132,5266.8,760
硅胶保鲜盖6件套,实测对比,comparisonSplitV1,倒置装满汤也不漏，省下一年保鲜膜钱,41000,1750,156,3104.4,610`

export function StrategyFeedbackView({
  rules,
  simulation,
  performanceRecords,
  geneProfile,
  simulating,
  onRunSimulation,
  onToggleRule,
  onCreateRule,
  onDeleteRule,
  onImportMetricsCsv,
  onApplyFeedbackToLab,
}: StrategyFeedbackViewProps) {
  const tableCaptionId = useId()
  const metricsFileRef = useRef<HTMLInputElement>(null)
  const [dailyBudget, setDailyBudget] = useState(2000)
  const [days, setDays] = useState(14)
  const [targetRoi, setTargetRoi] = useState(3.5)
  const [enableMab, setEnableMab] = useState(true)
  const [seed, setSeed] = useState(42)

  // 新增规则表单
  const [showAddRule, setShowAddRule] = useState(false)
  const [ruleName, setRuleName] = useState('')
  const [ruleType, setRuleType] = useState<'stopLoss' | 'scaleUp' | 'budgetCap'>('stopLoss')
  const [minSpend, setMinSpend] = useState(300)
  const [roiThreshold, setRoiThreshold] = useState(2.4)
  const [adjustPct, setAdjustPct] = useState(-100)

  // 首次进入页面时自动运行一次默认回测，立即可见对比曲线
  useEffect(() => {
    if (!simulation && !simulating) {
      onRunSimulation({
        dailyBudget,
        days,
        targetRoi,
        enableMabAllocation: enableMab,
        seed,
      })
    }
  }, [])

  const handleAddRule = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!ruleName.trim()) return
    onCreateRule({
      name: ruleName.trim(),
      ruleType,
      enabled: true,
      minSpend,
      roiThreshold,
      minOrders: ruleType === 'scaleUp' ? 3 : 0,
      budgetAdjustPercent: adjustPct,
      description: `消耗 ≥ ¥${minSpend} 且 ROI ${ruleType === 'stopLoss' ? '<' : '≥'} ${roiThreshold} 时触发`,
    })
    setRuleName('')
    setShowAddRule(false)
  }

  // 生成轻量化纯 SVG 双折线对比路径
  const series = simulation?.dailySeries ?? []
  const svgW = 680
  const svgH = 220
  const padL = 42
  const padR = 16
  const padT = 18
  const padB = 28
  const maxRoi = Math.max(
    5.5,
    ...series.map((p) => Math.max(p.baselineRoi, p.strategyRoi) * 1.12),
  )

  const toX = (idx: number) =>
    series.length <= 1
      ? padL
      : padL + (idx / (series.length - 1)) * (svgW - padL - padR)
  const toY = (roi: number) =>
    svgH - padB - (Math.min(roi, maxRoi) / maxRoi) * (svgH - padT - padB)

  const baselinePath = series
    .map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${toX(idx).toFixed(1)} ${toY(p.baselineRoi).toFixed(1)}`)
    .join(' ')
  const strategyPath = series
    .map((p, idx) => `${idx === 0 ? 'M' : 'L'} ${toX(idx).toFixed(1)} ${toY(p.strategyRoi).toFixed(1)}`)
    .join(' ')

  const summary = simulation?.summary

  return (
    <div className="space-y-6">
      {/* 回测沙箱控制栏 */}
      <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-bold text-[#141413]">
              投流策略规则引擎 &amp; Thompson Sampling（多臂老虎机）回测沙箱
            </h2>
            <p className="mt-0.5 text-xs text-[#62625d]">
              无需真实广告主余额即可验证「人工均分预算」与「IF-THEN 自动止损放量 + 汤普森采样动态倾斜」的 ROI 与 GMV 差异。
            </p>
          </div>
          <button
            type="button"
            disabled={simulating}
            onClick={() =>
              onRunSimulation({
                dailyBudget,
                days,
                targetRoi,
                enableMabAllocation: enableMab,
                seed,
              })
            }
            className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-5 py-2.5 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {simulating ? '正在运行沙箱回测...' : '重新运行多周期回测'}
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <label className="block text-xs">
            <span className="mb-1 block font-medium text-[#62625d]">日均预算 (¥)</span>
            <input
              type="number"
              min={200}
              max={100000}
              step={200}
              value={dailyBudget}
              onChange={(e) => setDailyBudget(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>
          <label className="block text-xs">
            <span className="mb-1 block font-medium text-[#62625d]">回测周期 (天)</span>
            <input
              type="number"
              min={3}
              max={30}
              value={days}
              onChange={(e) => setDays(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>
          <label className="block text-xs">
            <span className="mb-1 block font-medium text-[#62625d]">目标保本 ROI</span>
            <input
              type="number"
              min={1}
              max={15}
              step={0.1}
              value={targetRoi}
              onChange={(e) => setTargetRoi(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>
          <label className="block text-xs">
            <span className="mb-1 block font-medium text-[#62625d]">随机种子 Seed</span>
            <input
              type="number"
              min={1}
              max={9999}
              value={seed}
              onChange={(e) => setSeed(Number(e.target.value))}
              className="merchFieldInput numTabular text-xs"
            />
          </label>
          <label className="flex cursor-pointer items-center gap-2 self-end rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3 py-2 text-xs font-medium text-[#141413]">
            <input
              type="checkbox"
              checked={enableMab}
              onChange={(e) => setEnableMab(e.target.checked)}
              className="accent-[#ea580c]"
            />
            <span>启用 MAB 预算倾斜</span>
          </label>
        </div>
      </section>

      {/* 核心收益对比指标 */}
      {summary && (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-2xl border border-[#e4e4df] bg-white p-4">
            <div className="text-xs font-medium text-[#62625d]">策略引擎周期总 GMV</div>
            <div className="numTabular mt-2 text-2xl font-bold text-[#141413]">
              ¥{summary.strategyGmv.toLocaleString()}
            </div>
            <div className="numTabular mt-1 text-xs text-[#62625d]">
              人工均分对照组：¥{summary.baselineGmv.toLocaleString()}
            </div>
          </div>

          <div className="rounded-2xl border border-[#bbf7d0] bg-[#f0fdf4] p-4">
            <div className="flex items-center justify-between text-xs font-medium text-[#15803d]">
              <span>策略净增收 GMV</span>
              <TrendingUp className="h-4 w-4" />
            </div>
            <div className="numTabular mt-2 text-2xl font-bold text-[#15803d]">
              {summary.gmvLift >= 0 ? '+' : ''}¥{summary.gmvLift.toLocaleString()}
            </div>
            <div className="mt-1 text-xs text-[#166534]">等额预算下直接创造增量成交</div>
          </div>

          <div className="rounded-2xl border border-[#fed7aa] bg-[#fff4ed] p-4">
            <div className="text-xs font-medium text-[#c2410c]">综合 ROI 跃升</div>
            <div className="numTabular mt-2 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-[#ea580c]">{summary.strategyRoi}</span>
              <span className="text-xs font-semibold text-[#15803d]">
                ({summary.roiLiftPercent >= 0 ? '+' : ''}
                {summary.roiLiftPercent}%)
              </span>
            </div>
            <div className="numTabular mt-1 text-xs text-[#9a3412]">
              对照组综合 ROI：{summary.baselineRoi}
            </div>
          </div>

          <div className="rounded-2xl border border-[#e4e4df] bg-white p-4">
            <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
              <span>自动止损拦截素材</span>
              <ShieldAlert className="h-4 w-4 text-[#ea580c]" />
            </div>
            <div className="numTabular mt-2 text-2xl font-bold text-[#141413]">
              {summary.stoppedCreatives} 条
            </div>
            <div className="mt-1 text-xs text-[#62625d]">低效消耗已自动重分配至头部素材</div>
          </div>
        </section>
      )}

      {/* 逐日 ROI 对比折线图 + 内容基因洞察 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#141413]">逐日 ROI 表现对比曲线</h3>
            <div className="flex items-center gap-4 text-xs">
              <span className="inline-flex items-center gap-1.5 text-[#141413]">
                <span className="h-2.5 w-2.5 rounded-full bg-[#ea580c]" />
                MerchFlow 规则 + MAB
              </span>
              <span className="inline-flex items-center gap-1.5 text-[#62625d]">
                <span className="h-2.5 w-2.5 rounded-full bg-[#a1a1aa]" />
                人工固定均分
              </span>
            </div>
          </div>

          <div className="overflow-x-auto">
            <svg
              viewBox={`0 0 ${svgW} ${svgH}`}
              role="img"
              aria-label="策略组与对照组逐日 ROI 对比折线图"
              className="h-56 w-full min-w-[460px]"
            >
              {[0.25, 0.5, 0.75, 1.0].map((ratio) => {
                const y = toY(maxRoi * ratio)
                return (
                  <g key={ratio}>
                    <line
                      x1={padL}
                      y1={y}
                      x2={svgW - padR}
                      y2={y}
                      stroke="#efefeb"
                      strokeDasharray="4 4"
                    />
                    <text
                      x={padL - 8}
                      y={y + 4}
                      textAnchor="end"
                      fontSize="10"
                      fill="#71717a"
                    >
                      {(maxRoi * ratio).toFixed(1)}
                    </text>
                  </g>
                )
              })}

              {/* 对照组曲线 */}
              {baselinePath && (
                <path
                  d={baselinePath}
                  fill="none"
                  stroke="#a1a1aa"
                  strokeWidth="2"
                  strokeDasharray="5 4"
                />
              )}

              {/* 策略组曲线 */}
              {strategyPath && (
                <path d={strategyPath} fill="none" stroke="#ea580c" strokeWidth="2.8" />
              )}

              {series.map((pt, idx) => (
                <g key={pt.day}>
                  <circle cx={toX(idx)} cy={toY(pt.strategyRoi)} r="3.5" fill="#ea580c" />
                  <text
                    x={toX(idx)}
                    y={svgH - 8}
                    textAnchor="middle"
                    fontSize="10"
                    fill="#71717a"
                  >
                    D{pt.day}
                  </text>
                </g>
              ))}
            </svg>
          </div>
        </section>

        {/* 高转化基因洞察与反哺入口 */}
        <section className="flex flex-col justify-between rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-5">
          <div className="space-y-3">
            <div className="flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-[#ea580c]" />
              <h3 className="text-sm font-semibold text-[#141413]">数据反哺：高转化内容基因洞察</h3>
            </div>
            <div className="space-y-2.5">
              {(simulation?.feedbackInsights ?? []).map((insight, idx) => (
                <div
                  key={idx}
                  className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs leading-relaxed text-[#141413]"
                >
                  {insight}
                </div>
              ))}
            </div>
          </div>

          <button
            type="button"
            onClick={onApplyFeedbackToLab}
            className="mt-4 inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#141413] px-4 py-2.5 text-xs font-semibold text-white transition hover:bg-[#2d2d2b]"
          >
            将高转化基因带回「爆款实验室」继续裂变
            <ArrowUpRight className="h-3.5 w-3.5" />
          </button>
        </section>
      </div>

      {/* 下半区：规则管理 + 各素材预算倾斜表与审计日志 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="space-y-3 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#141413]">IF-THEN 投流策略规则</h3>
            <button
              type="button"
              onClick={() => setShowAddRule((prev) => !prev)}
              className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4df] px-2.5 py-1 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
            >
              <Plus className="h-3.5 w-3.5" />
              新建规则
            </button>
          </div>

          {showAddRule && (
            <form
              onSubmit={handleAddRule}
              className="space-y-2.5 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3 text-xs"
            >
              <input
                type="text"
                required
                minLength={2}
                placeholder="规则名称，如：午间低效快速止损"
                value={ruleName}
                onChange={(e) => setRuleName(e.target.value)}
                className="merchFieldInput text-xs"
              />
              <div className="grid grid-cols-3 gap-2">
                <select
                  value={ruleType}
                  onChange={(e) => setRuleType(e.target.value as 'stopLoss' | 'scaleUp' | 'budgetCap')}
                  className="merchFieldInput text-xs"
                >
                  <option value="stopLoss">自动止损</option>
                  <option value="scaleUp">爆量放量</option>
                  <option value="budgetCap">风控限额</option>
                </select>
                <input
                  type="number"
                  value={minSpend}
                  onChange={(e) => setMinSpend(Number(e.target.value))}
                  placeholder="消耗阈值"
                  className="merchFieldInput numTabular text-xs"
                />
                <input
                  type="number"
                  step="0.1"
                  value={roiThreshold}
                  onChange={(e) => setRoiThreshold(Number(e.target.value))}
                  placeholder="ROI 阈值"
                  className="merchFieldInput numTabular text-xs"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowAddRule(false)}
                  className="rounded-lg border border-[#e4e4df] bg-white px-3 py-1 text-xs text-[#62625d]"
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="rounded-lg bg-[#ea580c] px-3 py-1 text-xs font-semibold text-white"
                >
                  保存规则
                </button>
              </div>
            </form>
          )}

          <div className="space-y-2">
            {rules.map((rule) => (
              <div
                key={rule.id}
                className="flex items-start justify-between gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-[#141413]">{rule.name}</span>
                    <span className="rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#ea580c] border border-[#e4e4df]">
                      {rule.ruleType}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] text-[#62625d]">{rule.description}</p>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => onToggleRule(rule.id)}
                    className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
                      rule.enabled === 1
                        ? 'bg-[#dcfce7] text-[#15803d]'
                        : 'bg-[#e4e4df] text-[#62625d]'
                    }`}
                  >
                    {rule.enabled === 1 ? '已启用' : '已停用'}
                  </button>
                  <button
                    type="button"
                    aria-label={`删除规则 ${rule.name}`}
                    onClick={() => onDeleteRule(rule.id)}
                    className="rounded p-1 text-[#a1a1aa] hover:bg-white hover:text-[#b91c1c]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="space-y-4 lg:col-span-7">
          <div tabIndex={0} role="region" aria-labelledby={tableCaptionId} className="tableWrapper">
            <table className="merchTable">
              <caption id={tableCaptionId}>各素材风格/模板 MAB 预算分配与产出表现</caption>
              <thead>
                <tr>
                  <th scope="col">素材组合</th>
                  <th scope="col">均分预算</th>
                  <th scope="col">策略实耗</th>
                  <th scope="col">成交单</th>
                  <th scope="col">综合 ROI</th>
                  <th scope="col">状态</th>
                </tr>
              </thead>
              <tbody>
                {(simulation?.creativeBreakdown ?? []).map((row) => (
                  <tr key={row.creativeId}>
                    <th scope="row" className="text-xs">
                      <div className="font-semibold text-[#141413]">
                        {row.creativeId} · {row.styleTag}
                      </div>
                      <div className="font-mono text-[11px] font-normal text-[#62625d]">
                        {row.templateId}
                      </div>
                    </th>
                    <td data-label="均分预算" className="numTabular text-xs text-[#62625d]">
                      ¥{row.baselineSpend.toLocaleString()}
                    </td>
                    <td data-label="策略实耗" className="numTabular text-xs font-semibold text-[#141413]">
                      ¥{row.strategySpend.toLocaleString()}
                    </td>
                    <td data-label="成交单" className="numTabular text-xs text-[#141413]">
                      {row.orders}
                    </td>
                    <td data-label="综合 ROI" className="numTabular text-xs font-bold text-[#ea580c]">
                      {row.strategyRoi.toFixed(2)}
                    </td>
                    <td data-label="状态">
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                          row.status === 'scaled'
                            ? 'bg-[#dcfce7] text-[#15803d]'
                            : row.status === 'paused'
                              ? 'bg-[#fee2e2] text-[#b91c1c]'
                              : 'bg-[#efefeb] text-[#141413]'
                        }`}
                      >
                        {row.status === 'scaled' ? '放量中' : row.status === 'paused' ? '已止损' : '运行中'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-2xl border border-[#e4e4df] bg-[#141413] p-4 text-[#e4e4e7]">
            <div className="mb-2 text-xs font-semibold text-[#fb923c]">策略引擎自动执行审计日志</div>
            <div className="max-h-36 space-y-1 overflow-y-auto font-mono text-[11px] leading-relaxed">
              {(simulation?.auditLogs?.length ?? 0) === 0 ? (
                <div className="text-[#71717a]">当前规则阈值下未触发止损或放量事件。</div>
              ) : (
                simulation?.auditLogs.map((line, i) => <div key={i}>{line}</div>)
              )}
            </div>
          </div>
        </section>
      </div>

      {/* 底部：实盘 / CSV 投放效果回流与高转化基因自动反哺库 */}
      <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Dna className="h-4 w-4 text-[#ea580c]" />
            <div>
              <h3 className="text-sm font-semibold text-[#141413]">
                实盘 / CSV 效果回流库与高转化内容基因画像（已自动反哺爆款实验室）
              </h3>
              <p className="text-xs text-[#62625d]">
                导入真实投放 CSV 后，系统自动按加权 ROI 重排风格与模板优先级，并在下次裂变脚本时自动注入 Prompt。
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                const blob = new Blob(['\uFEFF' + SAMPLE_METRICS_CSV], {
                  type: 'text/csv;charset=utf-8;',
                })
                const url = URL.createObjectURL(blob)
                const link = document.createElement('a')
                link.href = url
                link.download = 'merchFlow_metrics_sample.csv'
                link.click()
                URL.revokeObjectURL(url)
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] px-3 py-1.5 text-xs font-medium text-[#62625d] hover:bg-[#efefeb]"
            >
              <Download className="h-3.5 w-3.5" />
              效果 CSV 模板
            </button>

            <input
              ref={metricsFileRef}
              type="file"
              accept=".csv,text/csv"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f) {
                  onImportMetricsCsv(f)
                  e.target.value = ''
                }
              }}
            />
            <button
              type="button"
              onClick={() => metricsFileRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
            >
              <Upload className="h-3.5 w-3.5" />
              导入投放效果 CSV
            </button>
          </div>
        </div>

        {geneProfile && (
          <div className="mb-4 grid grid-cols-1 gap-3 lg:grid-cols-12">
            <div className="rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3.5 text-xs lg:col-span-7">
              <div className="font-semibold text-[#c2410c]">
                当前自动注入脚本引擎的实盘基因（样本 {geneProfile.totalRecords} 条 · 综合 ROI {geneProfile.overallRoi}）
              </div>
              <p className="mt-1.5 leading-relaxed text-[#141413]">
                {geneProfile.promptInjectionPreview}
              </p>
            </div>
            <div className="grid grid-cols-3 gap-2 lg:col-span-5">
              {geneProfile.styleRanking.slice(0, 3).map((item, idx) => (
                <div
                  key={item.styleTag}
                  className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs"
                >
                  <div className="text-[11px] text-[#62625d]">TOP {idx + 1} 风格</div>
                  <div className="mt-0.5 font-semibold text-[#141413]">{item.styleTag}</div>
                  <div className="numTabular mt-1 text-sm font-bold text-[#ea580c]">
                    ROI {item.avgRoi}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {performanceRecords.slice(0, 6).map((rec) => (
            <div
              key={rec.id}
              className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-semibold text-[#141413]">{rec.productTitle}</span>
                <span className="numTabular shrink-0 rounded-full bg-[#dcfce7] px-2 py-0.5 font-bold text-[#15803d]">
                  ROI {rec.roi}
                </span>
              </div>
              <div className="mt-1 flex items-center gap-2 text-[11px] text-[#62625d]">
                <span>{rec.styleTag}</span>
                <span>·</span>
                <span className="font-mono">{rec.templateId}</span>
              </div>
              <div className="numTabular mt-1.5 text-[11px] text-[#141413]">
                成交 {rec.orders} 单 · GMV ¥{rec.gmv.toLocaleString()} · 消耗 ¥{rec.adSpend}
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
