/** V3 页面 06：MerchFlow Agent Harness 中心（A 自动质检自愈闭环 + C 多模型 Eval 评测 + B CLI/MCP 接入台） */

import { useEffect, useState } from 'react'
import {
  Activity,
  Award,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Copy,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  Wrench,
} from 'lucide-react'
import type {
  EvalBenchmarkRunItem,
  EvalCandidateSpec,
  EvalPresetsResponse,
  HarnessOverview,
  McpToolsMetaResponse,
} from '../types/harnessTypes'
import type { ProductItem } from '../types/merchFlowTypes'
import type { VideoVariantItem } from '../types/v2Types'

interface HarnessLabViewProps {
  section: 'loop' | 'eval' | 'mcp'
  overview: HarnessOverview | undefined
  variants: VideoVariantItem[]
  products: ProductItem[]
  evalPresets: EvalPresetsResponse | undefined
  evalRuns: EvalBenchmarkRunItem[]
  mcpMeta: McpToolsMetaResponse | undefined
  busyVerifyId: string | null
  busyRepairId: string | null
  runningEval: boolean
  runningMcpCall: boolean
  mcpCallResult: Record<string, unknown> | null
  onVerifyVariant: (variantId: string) => void
  onRepairVariant: (variantId: string, forceRerenderFirst?: boolean, humanFeedback?: string) => void
  onRunEval: (payload: {
    name?: string
    productId?: string
    includeRepairLoop: boolean
    maxRepairRounds?: number
    candidates: EvalCandidateSpec[]
  }) => void
  onRunEvalSuite: (payload: {
    name?: string
    productIds: string[]
    maxProducts?: number
    includeRepairLoop: boolean
    maxRepairRounds?: number
    candidates: EvalCandidateSpec[]
  }) => void
  onExecuteMcpTool: (toolName: string, args: Record<string, unknown>) => void
  onCopySuccess: (msg: string) => void
}

function statusBadge(status?: string) {
  if (status === 'passed') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#bbf7d0] bg-[#f0fdf4] px-2 py-0.5 text-[11px] font-semibold text-[#15803d]">
        <CheckCircle2 className="h-3 w-3" /> 一次过检
      </span>
    )
  }
  if (status === 'repaired') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#fed7aa] bg-[#fff4ed] px-2 py-0.5 text-[11px] font-semibold text-[#c2410c]">
        <Wrench className="h-3 w-3" /> 自愈达标
      </span>
    )
  }
  if (status === 'needsAttention') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#fecaca] bg-[#fef2f2] px-2 py-0.5 text-[11px] font-semibold text-[#b91c1c]">
        待关注
      </span>
    )
  }
  if (status === 'running') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-[#bfdbfe] bg-[#eff6ff] px-2 py-0.5 text-[11px] font-semibold text-[#1d4ed8]">
        自愈中...
      </span>
    )
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-[#e4e4df] bg-[#fafaf8] px-2 py-0.5 text-[11px] text-[#62625d]">
      未质检
    </span>
  )
}

export function HarnessLabView({
  section,
  overview,
  variants,
  products,
  evalPresets,
  evalRuns,
  mcpMeta,
  busyVerifyId,
  busyRepairId,
  runningEval,
  runningMcpCall,
  mcpCallResult,
  onVerifyVariant,
  onRepairVariant,
  onRunEval,
  onRunEvalSuite,
  onExecuteMcpTool,
  onCopySuccess,
}: HarnessLabViewProps) {
  const [expandedVariantId, setExpandedVariantId] = useState<string | null>(null)
  const [showEvalSamples, setShowEvalSamples] = useState(false)

  // Eval 表单状态
  const [evalMode, setEvalMode] = useState<'single' | 'suite'>('single')
  const [evalName, setEvalName] = useState('')
  const [evalProductId, setEvalProductId] = useState('')
  const [suiteProductIds, setSuiteProductIds] = useState<string[]>([])
  const [includeRepairLoop, setIncludeRepairLoop] = useState(true)
  const [candidates, setCandidates] = useState<EvalCandidateSpec[]>([])
  const [selectedEvalRunId, setSelectedEvalRunId] = useState<string>('')
  const [previewVideoUrl, setPreviewVideoUrl] = useState<string | null>(null)

  // MCP 在线试调状态
  const [selectedTool, setSelectedTool] = useState('merchflow_overview')
  const [toolArgsJson, setToolArgsJson] = useState('{}')
  const [toolArgsError, setToolArgsError] = useState('')

  useEffect(() => {
    if (!evalProductId && products.length > 0) {
      setEvalProductId(products[0].id)
    }
    if (suiteProductIds.length === 0 && products.length > 0) {
      setSuiteProductIds(products.slice(0, Math.min(3, products.length)).map((p) => p.id))
    }
  }, [products, evalProductId, suiteProductIds.length])

  useEffect(() => {
    if (candidates.length === 0 && evalPresets?.defaultCandidates?.length) {
      setCandidates(evalPresets.defaultCandidates)
    }
  }, [evalPresets, candidates.length])

  useEffect(() => {
    if (evalRuns.length > 0 && !selectedEvalRunId) {
      setSelectedEvalRunId(evalRuns[0].id)
    }
  }, [evalRuns, selectedEvalRunId])

  const activeEvalRun = evalRuns.find((r) => r.id === selectedEvalRunId) ?? evalRuns[0]

  const filteredVariants = variants.filter((v) => {
    if (v.renderStatus !== 'completed') return false
    if (!showEvalSamples && v.styleTag === 'Eval评测') return false
    return true
  })

  const copyText = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text)
      onCopySuccess(`已复制${label}到剪贴板`)
    } catch {
      onCopySuccess(`请手动选中复制${label}`)
    }
  }

  const addCandidateRow = () => {
    const idx = candidates.length + 1
    setCandidates((prev) => [
      ...prev,
      {
        label: `自定义组合 #${idx}`,
        llmProviderId: 'local',
        ttsProviderId: 'local',
        templateId: 'hookTopBarV2',
      },
    ])
  }

  const handleMcpRun = () => {
    try {
      const parsed = toolArgsJson.trim() ? JSON.parse(toolArgsJson) : {}
      if (typeof parsed !== 'object' || Array.isArray(parsed) || parsed === null) {
        setToolArgsError('参数必须是 JSON 对象，例如 {"limit": 5}')
        return
      }
      setToolArgsError('')
      onExecuteMcpTool(selectedTool, parsed as Record<string, unknown>)
    } catch (e) {
      setToolArgsError(`JSON 语法错误: ${(e as Error).message}`)
    }
  }

  return (
    <div className="space-y-5">
      {/* 仅在质检与自愈视图顶部展示核心 KPI 指标条，进入评测与 MCP 时首屏直接操作 */}
      {section === 'loop' && (
        <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-xl border border-[#e4e4de] bg-white p-4">
            <div className="text-[11px] font-semibold text-[#62625d]">Pass@1 首轮过检率</div>
            <div className="numTabular mt-1.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-[#141413]">
                {overview ? `${overview.passAt1Rate}%` : '0%'}
              </span>
              <span className="text-xs text-[#15803d]">
                {overview?.passedFirstTryCount ?? 0} / {overview?.totalCheckedVariants ?? 0} 条
              </span>
            </div>
          </div>

          <div className="rounded-xl border border-[#e4e4de] bg-white p-4">
            <div className="text-[11px] font-semibold text-[#62625d]">Harness 自愈后总通过率</div>
            <div className="numTabular mt-1.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-[#ea580c]">
                {overview ? `${overview.finalPassRate}%` : '0%'}
              </span>
              <span className="text-xs text-[#62625d]">
                自愈挽救 {overview?.repairedCount ?? 0} 条
              </span>
            </div>
          </div>

          <div className="rounded-xl border border-[#e4e4de] bg-white p-4">
            <div className="text-[11px] font-semibold text-[#62625d]">7 维确定性+VLM 均分</div>
            <div className="numTabular mt-1.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-[#141413]">
                {overview ? overview.avgHarnessScore.toFixed(1) : '0.0'}
              </span>
              <span className="text-xs text-[#62625d]">/ 100 分</span>
            </div>
          </div>

          <div className="rounded-xl border border-[#e4e4de] bg-white p-4">
            <div className="text-[11px] font-semibold text-[#62625d]">Agent 接入能力</div>
            <div className="numTabular mt-1.5 flex items-baseline gap-2">
              <span className="text-2xl font-bold text-[#141413]">{overview?.mcpToolCount ?? 14}</span>
              <span className="text-xs text-[#62625d]">
                MCP 工具 · {overview?.totalEvalRuns ?? 0} 次 Eval
              </span>
            </div>
          </div>
        </section>
      )}

      {/* ================= 子视图 A：自动质检与失败自愈闭环 ================= */}
      {section === 'loop' && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#e4e4df] bg-white px-5 py-3.5">
            <div>
              <h2 className="text-sm font-bold text-[#141413]">
                成片 7 维确定性 + 多模态视觉质检台账与自愈追踪
              </h2>
              <p className="mt-0.5 text-xs text-[#62625d]">
                实测媒体完整性、音画同步、FFmpeg 黑帧/死帧、口播响度、广告法词库、防重指纹及第 7 维多模态视觉清晰度与防遮挡；支持一键自愈重渲。
              </p>
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[#62625d]">
              <input
                type="checkbox"
                checked={showEvalSamples}
                onChange={(e) => setShowEvalSamples(e.target.checked)}
                className="accent-[#ea580c]"
              />
              显示 Eval 评测样片
            </label>
          </div>

          <div className="space-y-3">
            {filteredVariants.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#e4e4df] bg-white p-10 text-center text-xs text-[#62625d]">
                暂无已完成渲染的成片。前往「03 单品与5桶混剪」生成视频，或在「C 多模型 Eval」启动评测后即可在此查看全套质检与自愈轨迹。
              </div>
            ) : (
              filteredVariants.map((v) => {
                const expanded = expandedVariantId === v.id
                const isVerifying = busyVerifyId === v.id
                const isRepairing = busyRepairId === v.id
                const score = Number(v.harnessScore ?? v.qcReport?.harnessScore ?? 0)
                const traceList = v.harnessTrace ?? []
                const latestChecks =
                  traceList.length > 0
                    ? traceList[traceList.length - 1].checks ?? []
                    : v.qcReport?.harnessChecks ?? []

                return (
                  <div
                    key={v.id}
                    className="rounded-2xl border border-[#e4e4df] bg-white p-4 transition hover:border-[#d6d6ce]"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#fb923c]">
                            {v.trackingCode || v.id.slice(0, 8)}
                          </span>
                          <span className="truncate text-sm font-bold text-[#141413]">{v.title}</span>
                          {statusBadge(v.harnessStatus)}
                          <span className="numTabular rounded-md border border-[#e4e4df] bg-[#fafaf8] px-2 py-0.5 font-mono text-xs font-bold text-[#141413]">
                            {score.toFixed(1)} / 100
                          </span>
                          {(v.repairAttempts ?? 0) > 0 && (
                            <span className="text-[11px] font-medium text-[#c2410c]">
                              自愈 {v.repairAttempts} 轮
                            </span>
                          )}
                        </div>
                        <div className="mt-1.5 flex flex-wrap gap-3 text-[11px] text-[#62625d]">
                          <span>版式：{v.templateId}</span>
                          <span>规格：{v.qcReport?.resolution ?? '-'} · {v.qcReport?.durationSec ?? '-'}s</span>
                          <span>体积：{v.qcReport?.fileSizeKb ?? '-'} KB</span>
                          <span>状态：{v.currentStep}</span>
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={isVerifying || isRepairing}
                          onClick={() => onVerifyVariant(v.id)}
                          className="inline-flex items-center gap-1.5 rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#efefeb] disabled:opacity-50"
                        >
                          <RefreshCw className={`h-3.5 w-3.5 ${isVerifying ? 'animate-spin' : ''}`} />
                          {isVerifying ? '质检中...' : '7 维质检'}
                        </button>

                        <button
                          type="button"
                          disabled={isVerifying || isRepairing}
                          onClick={() => onRepairVariant(v.id, false)}
                          className="inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                        >
                          <Wrench className="h-3.5 w-3.5" />
                          {isRepairing ? '自愈重渲中...' : '自动自愈闭环'}
                        </button>

                        <button
                          type="button"
                          onClick={() => setExpandedVariantId(expanded ? null : v.id)}
                          className="inline-flex items-center gap-1 rounded-xl border border-[#e4e4df] px-2.5 py-1.5 text-xs text-[#62625d] hover:bg-[#fafaf8]"
                        >
                          轨迹
                          {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                        </button>
                      </div>
                    </div>

                    {/* 7 维分项概览芯片 */}
                    {latestChecks.length > 0 && (
                      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
                        {latestChecks.map((chk) => (
                          <div
                            key={chk.checkId}
                            className={`rounded-xl border px-2.5 py-1.5 text-[11px] ${
                              chk.passed
                                ? 'border-[#bbf7d0] bg-[#f0fdf4]/70 text-[#166534]'
                                : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-1 font-semibold">
                              <span className="truncate">{chk.name}</span>
                              <span className="numTabular font-mono">
                                {chk.score}/{chk.weight}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {/* 展开完整 Generate → Verify → Repair 闭环轨迹 */}
                    {expanded && (
                      <div className="mt-4 space-y-3 border-t border-[#e4e4df] pt-4">
                        <div className="text-xs font-bold text-[#141413]">
                          完整 Harness 执行轨迹（共 {traceList.length || 1} 轮）
                        </div>
                        {traceList.length === 0 ? (
                          <p className="text-xs text-[#62625d]">
                            尚未记录多轮闭环轨迹，点击「自动自愈闭环」即可执行并记录完整回放数据。
                          </p>
                        ) : (
                          traceList.map((step) => (
                            <div
                              key={step.round}
                              className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex items-center gap-2 font-semibold text-[#141413]">
                                  <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] text-white">
                                    Round {step.round}
                                  </span>
                                  <span>
                                    {step.phase === 'humanDirectedRepair'
                                      ? '人工批注定向自愈'
                                      : step.phase === 'initialVerify'
                                        ? '首轮 7 维质检'
                                        : `第 ${step.round} 轮自愈复检`}
                                  </span>
                                  <span className="numTabular font-mono text-[#ea580c]">
                                    得分 {step.score}/100
                                  </span>
                                </div>
                                <span className="font-mono text-[11px] text-[#62625d]">
                                  {step.timestamp} · 渲染 {(step.renderMs / 1000).toFixed(2)}s · 质检 {step.verifyMs}ms
                                </span>
                              </div>

                              {step.blockingFailures.length > 0 && (
                                <div className="mt-2 rounded-lg border border-[#fecaca] bg-[#fef2f2] px-2.5 py-1.5 text-[11px] text-[#b91c1c]">
                                  阻断项：{step.blockingFailures.join(' ｜ ')}
                                </div>
                              )}

                              {step.repairActions.length > 0 && (
                                <div className="mt-2 rounded-lg border border-[#fed7aa] bg-[#fff4ed] px-2.5 py-1.5 text-[11px] text-[#c2410c]">
                                  自动修复动作：{step.repairActions.join('；')}
                                </div>
                              )}

                              {step.checks && step.checks.length > 0 && (
                                <div className="mt-2 space-y-1 text-[11px] text-[#62625d]">
                                  {step.checks.map((c) => (
                                    <div key={c.checkId} className="flex items-start justify-between gap-2">
                                      <span>
                                        <strong className={c.passed ? 'text-[#15803d]' : 'text-[#b91c1c]'}>
                                          [{c.passed ? 'PASS' : 'FAIL'}] {c.name}：
                                        </strong>
                                        {c.detail}
                                      </span>
                                      <span className="numTabular shrink-0 font-mono">
                                        {c.score}/{c.weight}
                                      </span>
                                    </div>
                                  ))}
                                </div>
                              )}
                            </div>
                          ))
                        )}
                      </div>
                    )}
                  </div>
                )
              })
            )}
          </div>
        </section>
      )}

      {/* ================= 子视图 C：多模型端到端 Eval 对比评测 ================= */}
      {section === 'eval' && (
        <section className="space-y-5">
          {/* 配置并启动新 Eval 任务 */}
          <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-bold text-[#141413]">
                    多模型组合端到端评测（Eval Harness）
                  </h2>
                  <div className="inline-flex rounded-lg border border-[#e4e4df] bg-[#fafaf8] p-0.5 text-[11px]">
                    <button
                      type="button"
                      onClick={() => setEvalMode('single')}
                      className={`rounded-md px-2.5 py-0.5 font-semibold ${
                        evalMode === 'single' ? 'bg-[#141413] text-white' : 'text-[#62625d]'
                      }`}
                    >
                      单商品对比
                    </button>
                    <button
                      type="button"
                      onClick={() => setEvalMode('suite')}
                      className={`rounded-md px-2.5 py-0.5 font-semibold ${
                        evalMode === 'suite' ? 'bg-[#ea580c] text-white' : 'text-[#62625d]'
                      }`}
                    >
                      多商品批量 Suite
                    </button>
                  </div>
                </div>
                <p className="mt-0.5 text-xs text-[#62625d]">
                  {evalMode === 'suite'
                    ? '勾选多款不同类目商品批量跑测，聚合统计跨商品 Pass@1、自愈率、P50/P95 耗时、评分方差与总成本。'
                    : '固定同一款商品与 5 桶镜头，端到端真机跑完「脚本 → 配音 → FFmpeg V2 渲染 → 7 维 Verifier 质检」。'}
                </p>
              </div>
              <button
                type="button"
                disabled={
                  runningEval ||
                  candidates.length === 0 ||
                  (evalMode === 'suite' && suiteProductIds.length === 0)
                }
                onClick={() => {
                  if (evalMode === 'suite') {
                    onRunEvalSuite({
                      name: evalName.trim() || undefined,
                      productIds: suiteProductIds,
                      maxProducts: suiteProductIds.length || 3,
                      includeRepairLoop,
                      maxRepairRounds: includeRepairLoop ? 1 : 0,
                      candidates,
                    })
                  } else {
                    onRunEval({
                      name: evalName.trim() || undefined,
                      productId: evalProductId || undefined,
                      includeRepairLoop,
                      maxRepairRounds: includeRepairLoop ? 1 : 0,
                      candidates,
                    })
                  }
                }}
                className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-4 py-2.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
              >
                <Activity className={`h-4 w-4 ${runningEval ? 'animate-spin' : ''}`} />
                {runningEval
                  ? '真机端到端评测中（请稍候）...'
                  : evalMode === 'suite'
                    ? `启动多商品基准 (${suiteProductIds.length}品 × ${candidates.length}组)`
                    : `一键运行 ${candidates.length} 组横向评测`}
              </button>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-3">
              <div>
                <label className="block text-[11px] font-semibold text-[#62625d]">评测任务名称（可选）</label>
                <input
                  type="text"
                  value={evalName}
                  onChange={(e) => setEvalName(e.target.value)}
                  placeholder="例如：3品跨类目版式与语音稳定性基准"
                  className="merchFieldInput mt-1 text-xs"
                />
              </div>

              {evalMode === 'single' ? (
                <div>
                  <label className="block text-[11px] font-semibold text-[#62625d]">固定评测商品</label>
                  <select
                    value={evalProductId}
                    onChange={(e) => setEvalProductId(e.target.value)}
                    className="merchFieldInput mt-1 text-xs"
                  >
                    {products.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.title}（¥{p.price} · 选品分 {p.aiScore}）
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div>
                  <label className="block text-[11px] font-semibold text-[#62625d]">
                    勾选基准集商品（已选 {suiteProductIds.length} 款，最多 6 款）
                  </label>
                  <div className="mt-1 flex max-h-20 flex-wrap gap-1.5 overflow-y-auto rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2">
                    {products.slice(0, 8).map((p) => {
                      const picked = suiteProductIds.includes(p.id)
                      return (
                        <button
                          key={p.id}
                          type="button"
                          onClick={() =>
                            setSuiteProductIds((prev) =>
                              picked
                                ? prev.filter((x) => x !== p.id)
                                : prev.length < 6
                                  ? [...prev, p.id]
                                  : prev,
                            )
                          }
                          className={`rounded-lg border px-2 py-0.5 text-[11px] ${
                            picked
                              ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#c2410c]'
                              : 'border-[#e4e4df] bg-white text-[#62625d]'
                          }`}
                        >
                          {p.title.slice(0, 10)}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}

              <div className="flex items-end pb-2">
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-[#141413]">
                  <input
                    type="checkbox"
                    checked={includeRepairLoop}
                    onChange={(e) => setIncludeRepairLoop(e.target.checked)}
                    className="accent-[#ea580c]"
                  />
                  同时测试自愈闭环（Pass@1 + 自愈后 Pass@K）
                </label>
              </div>
            </div>

            {/* 候选模型矩阵编辑表 */}
            <div className="mt-4 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold text-[#62625d]">候选对比组合矩阵（最多 8 组）</span>
                <button
                  type="button"
                  disabled={candidates.length >= 8}
                  onClick={addCandidateRow}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-2.5 py-1 text-[11px] font-semibold text-[#141413] hover:bg-[#efefeb] disabled:opacity-40"
                >
                  <Plus className="h-3 w-3" /> 添加对比组合
                </button>
              </div>

              <div className="space-y-2">
                {candidates.map((cand, idx) => (
                  <div
                    key={idx}
                    className="grid grid-cols-1 gap-2 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2.5 md:grid-cols-12"
                  >
                    <input
                      type="text"
                      value={cand.label}
                      onChange={(e) => {
                        const val = e.target.value
                        setCandidates((prev) => prev.map((c, i) => (i === idx ? { ...c, label: val } : c)))
                      }}
                      className="merchFieldInput text-xs md:col-span-4"
                      placeholder="组合标签"
                    />
                    <select
                      value={cand.llmProviderId}
                      onChange={(e) => {
                        const val = e.target.value
                        setCandidates((prev) =>
                          prev.map((c, i) => (i === idx ? { ...c, llmProviderId: val } : c)),
                        )
                      }}
                      className="merchFieldInput text-xs md:col-span-3"
                    >
                      {(evalPresets?.availableLlmProviders ?? [{ providerId: 'local', displayName: '本地规则基线', defaultModel: '' }]).map(
                        (p) => (
                          <option key={p.providerId} value={p.providerId}>
                            文本：{p.displayName.split('（')[0]}
                          </option>
                        ),
                      )}
                    </select>
                    <select
                      value={cand.ttsProviderId}
                      onChange={(e) => {
                        const val = e.target.value
                        setCandidates((prev) =>
                          prev.map((c, i) => (i === idx ? { ...c, ttsProviderId: val } : c)),
                        )
                      }}
                      className="merchFieldInput text-xs md:col-span-2"
                    >
                      {(evalPresets?.availableTtsProviders ?? [{ providerId: 'local', displayName: '离线快速轨', defaultVoice: '' }]).map(
                        (t) => (
                          <option key={t.providerId} value={t.providerId}>
                            语音：{t.displayName.split('（')[0]}
                          </option>
                        ),
                      )}
                    </select>
                    <select
                      value={cand.templateId}
                      onChange={(e) => {
                        const val = e.target.value as EvalCandidateSpec['templateId']
                        setCandidates((prev) => prev.map((c, i) => (i === idx ? { ...c, templateId: val } : c)))
                      }}
                      className="merchFieldInput text-xs md:col-span-2"
                    >
                      <option value="hookTopBarV2">顶部钩子版</option>
                      <option value="cleanFullScreenV2">纯净全屏版</option>
                      <option value="beforeAfterSplitV2">上下对比版</option>
                    </select>
                    <button
                      type="button"
                      disabled={candidates.length <= 1}
                      onClick={() => setCandidates((prev) => prev.filter((_, i) => i !== idx))}
                      aria-label="删除组合"
                      className="inline-flex items-center justify-center rounded-lg border border-[#e4e4df] bg-white text-[#62625d] hover:text-[#b91c1c] disabled:opacity-30 md:col-span-1"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 评测报告展示区 */}
          {activeEvalRun && (
            <div className="space-y-4 rounded-2xl border border-[#e4e4df] bg-white p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Award className="h-4 w-4 text-[#ea580c]" />
                    <h3 className="text-sm font-bold text-[#141413]">{activeEvalRun.name}</h3>
                    <span className="rounded-full bg-[#fff4ed] px-2.5 py-0.5 text-[11px] font-semibold text-[#c2410c]">
                      冠军：{activeEvalRun.winnerLabel}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#62625d]">
                    评测商品：{activeEvalRun.productTitle} · 总耗时 {(activeEvalRun.totalDurationMs / 1000).toFixed(2)}s ·
                    阈值 {activeEvalRun.passScoreThreshold} 分
                  </p>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {evalRuns.length > 1 && (
                    <select
                      value={activeEvalRun.id}
                      onChange={(e) => setSelectedEvalRunId(e.target.value)}
                      className="merchFieldInput w-56 text-xs"
                    >
                      {evalRuns.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.name} ({r.candidateCount}组)
                        </option>
                      ))}
                    </select>
                  )}
                  <button
                    type="button"
                    onClick={() => void copyText(activeEvalRun.markdownReport, ' Markdown 评测报告')}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-[#141413] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
                  >
                    <Copy className="h-3.5 w-3.5 text-[#fb923c]" />
                    复制 Markdown 报告
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#e4e4df] bg-[#fafaf8] text-[#62625d]">
                      <th className="p-2.5 font-semibold">排名</th>
                      <th className="p-2.5 font-semibold">候选组合</th>
                      <th className="p-2.5 font-semibold">文本 / 语音 / 版式</th>
                      <th className="p-2.5 font-semibold">Pass@1</th>
                      <th className="p-2.5 font-semibold">质检分 (初→终)</th>
                      <th className="p-2.5 font-semibold">总耗时</th>
                      <th className="p-2.5 font-semibold">预估成本</th>
                      <th className="p-2.5 font-semibold">样片</th>
                    </tr>
                  </thead>
                  <tbody>
                    {activeEvalRun.results.map((r) => (
                      <tr key={r.rank} className="border-b border-[#e4e4df]">
                        <td className="numTabular p-2.5 font-mono font-bold text-[#ea580c]">#{r.rank}</td>
                        <td className="p-2.5">
                          <div className="font-semibold text-[#141413]">{r.label}</div>
                          {r.note && <div className="mt-0.5 text-[10px] text-[#62625d]">{r.note}</div>}
                        </td>
                        <td className="p-2.5 text-[11px] text-[#62625d]">
                          <div>{r.llmUsedLabel}</div>
                          <div className="font-mono text-[10px]">
                            {r.ttsUsedLabel} · {r.templateId}
                          </div>
                        </td>
                        <td className="p-2.5">
                          {r.isSuite ? (
                            <span className="numTabular rounded-full bg-[#f0fdf4] px-2 py-0.5 text-[11px] font-semibold text-[#15803d]">
                              {r.passAt1Rate ?? 0}% ({r.sampleCount}品)
                            </span>
                          ) : (
                            <span
                              className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                                r.passAt1
                                  ? 'bg-[#f0fdf4] text-[#15803d]'
                                  : 'bg-[#fff4ed] text-[#c2410c]'
                              }`}
                            >
                              {r.passAt1 ? '一次通过' : `自愈 ${r.repairAttempts} 轮`}
                            </span>
                          )}
                        </td>
                        <td className="numTabular p-2.5 font-mono font-bold text-[#141413]">
                          {r.isSuite ? (
                            <span>
                              <span className="text-[#15803d]">{r.finalScore}</span> ± {r.scoreStdDev ?? 0}
                            </span>
                          ) : (
                            <>
                              {r.initialScore} → <span className="text-[#15803d]">{r.finalScore}</span>
                            </>
                          )}
                        </td>
                        <td className="numTabular p-2.5 font-mono">
                          {r.isSuite && r.p50LatencyMs !== undefined ? (
                            <div>
                              <div>P50 {(r.p50LatencyMs / 1000).toFixed(2)}s</div>
                              <div className="text-[10px] text-[#62625d]">
                                P95 {((r.p95LatencyMs ?? r.p50LatencyMs) / 1000).toFixed(2)}s
                              </div>
                            </div>
                          ) : (
                            `${(r.totalLatencyMs / 1000).toFixed(2)}s`
                          )}
                        </td>
                        <td className="numTabular p-2.5 font-mono" title={r.costBasis}>
                          ¥{r.estimatedCostCny.toFixed(5)}
                        </td>
                        <td className="p-2.5">
                          {r.sampleVideoUrl ? (
                            <button
                              type="button"
                              onClick={() => setPreviewVideoUrl(r.sampleVideoUrl)}
                              className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-2.5 py-1 text-[11px] font-semibold text-[#141413] hover:bg-[#efefeb]"
                            >
                              <Play className="h-3 w-3 text-[#ea580c]" /> 播放
                            </button>
                          ) : (
                            '-'
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {previewVideoUrl && (
                <div className="flex flex-wrap items-center gap-4 rounded-xl border border-[#e4e4df] bg-[#141413] p-4 text-white">
                  <div className="aspect-[9/16] w-44 overflow-hidden rounded-xl bg-black">
                    <video
                      key={previewVideoUrl}
                      src={previewVideoUrl}
                      controls
                      autoPlay
                      loop
                      playsInline
                      className="h-full w-full object-cover"
                    />
                  </div>
                  <div className="flex-1 space-y-2 text-xs">
                    <div className="font-semibold text-[#fb923c]">Eval 实测样片回放</div>
                    <p className="font-mono text-[11px] text-white/70">{previewVideoUrl}</p>
                    <button
                      type="button"
                      onClick={() => setPreviewVideoUrl(null)}
                      className="rounded-lg bg-white/10 px-3 py-1.5 text-xs hover:bg-white/20"
                    >
                      关闭播放器
                    </button>
                  </div>
                </div>
              )}
            </div>
          )}
        </section>
      )}

      {/* ================= 子视图 B：CLI 与标准 MCP Server 接入台 ================= */}
      {section === 'mcp' && (
        <section className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* 左侧：Claude Code / Cursor 一键接入配置 + CLI 命令速查 */}
          <div className="space-y-4 lg:col-span-5">
            <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-[#141413]">Claude Code / Cursor MCP 配置</h3>
                <button
                  type="button"
                  onClick={() =>
                    void copyText(
                      JSON.stringify(mcpMeta?.clientConfig.claudeOrCursorConfig ?? {}, null, 2),
                      ' MCP 配置 JSON',
                    )
                  }
                  className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-2.5 py-1 text-[11px] font-semibold text-white"
                >
                  <Copy className="h-3 w-3 text-[#fb923c]" /> 复制配置
                </button>
              </div>
              <p className="mt-1 text-xs text-[#62625d]">
                标准 stdio JSON-RPC 2.0 协议，也支持 HTTP 端点{' '}
                <code className="font-mono text-[#ea580c]">
                  {mcpMeta?.clientConfig.httpEndpoint ?? '/api/harness/mcp'}
                </code>
              </p>
              <pre className="mt-3 overflow-x-auto rounded-xl bg-[#141413] p-3.5 font-mono text-[11px] leading-relaxed text-[#f5f5f4]">
                {JSON.stringify(mcpMeta?.clientConfig.claudeOrCursorConfig ?? {}, null, 2)}
              </pre>
            </div>

            <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <h3 className="text-sm font-bold text-[#141413]">merchflow CLI 常用命令</h3>
              <div className="mt-3 space-y-1.5">
                {(mcpMeta?.clientConfig.cliExamples ?? []).map((cmd) => (
                  <div
                    key={cmd}
                    className="flex items-center justify-between gap-2 rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3 py-2 font-mono text-[11px] text-[#141413]"
                  >
                    <span className="truncate">{cmd}</span>
                    <button
                      type="button"
                      onClick={() => void copyText(cmd, ' CLI 命令')}
                      className="shrink-0 text-[#62625d] hover:text-[#ea580c]"
                      aria-label="复制命令"
                    >
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* 右侧：12 个标准 MCP 工具清单 + 在线 JSON-RPC 2.0 演练台 */}
          <div className="space-y-4 lg:col-span-7">
            <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <h3 className="text-sm font-bold text-[#141413]">
                在线 MCP JSON-RPC 2.0 工具演练台（实时直连真实后端）
              </h3>
              <div className="mt-3 space-y-3">
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                  <select
                    value={selectedTool}
                    onChange={(e) => {
                      setSelectedTool(e.target.value)
                      setToolArgsJson('{}')
                      setToolArgsError('')
                    }}
                    className="merchFieldInput text-xs sm:col-span-2"
                  >
                    {(mcpMeta?.tools ?? []).map((t) => (
                      <option key={t.name} value={t.name}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    disabled={runningMcpCall}
                    onClick={handleMcpRun}
                    className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {runningMcpCall ? '调用中...' : '执行 tools/call'}
                  </button>
                </div>

                <p className="text-xs text-[#62625d]">
                  {mcpMeta?.tools.find((t) => t.name === selectedTool)?.description}
                </p>

                <div>
                  <label className="block text-[11px] font-semibold text-[#62625d]">
                    arguments（JSON 对象）
                  </label>
                  <textarea
                    rows={3}
                    value={toolArgsJson}
                    onChange={(e) => setToolArgsJson(e.target.value)}
                    className="merchFieldInput mt-1 font-mono text-xs"
                  />
                  {toolArgsError && <p className="mt-1 text-[11px] text-[#b91c1c]">{toolArgsError}</p>}
                </div>

                {mcpCallResult && (
                  <pre className="max-h-72 overflow-auto rounded-xl bg-[#141413] p-3.5 font-mono text-[11px] leading-relaxed text-[#bbf7d0]">
                    {JSON.stringify(mcpCallResult, null, 2)}
                  </pre>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
              <h3 className="text-sm font-bold text-[#141413]">
                已注册 MCP 工具全集（{mcpMeta?.tools.length ?? 0} 个工具 · {mcpMeta?.resources.length ?? 0} 个资源）
              </h3>
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {(mcpMeta?.tools ?? []).map((t) => (
                  <button
                    key={t.name}
                    type="button"
                    onClick={() => {
                      setSelectedTool(t.name)
                      setToolArgsJson('{}')
                    }}
                    className={`rounded-xl border p-2.5 text-left transition ${
                      selectedTool === t.name
                        ? 'border-[#ea580c] bg-[#fff4ed]'
                        : 'border-[#e4e4df] bg-[#fafaf8] hover:border-[#d6d6ce]'
                    }`}
                  >
                    <div className="font-mono text-xs font-bold text-[#141413]">{t.name}</div>
                    <p className="mt-1 line-clamp-2 text-[11px] text-[#62625d]">{t.description}</p>
                  </button>
                ))}
              </div>
            </div>
          </div>
        </section>
      )}
    </div>
  )
}
