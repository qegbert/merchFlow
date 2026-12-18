/** 04 工作流模板与分发定时调度视图：可一键复用的全自动工作流 + AI 发布标题包 + 持久化定时/幂等队列 */

import { useEffect, useId, useState } from 'react'
import { Clock, Play, Plug, Plus, Send, Sparkles, Trash2, Workflow } from 'lucide-react'
import type {
  ChannelAdapterMeta,
  DistributionJobItem,
  PublishKitResult,
  RenderTaskItem,
  WorkflowTemplateItem,
} from '../types/merchFlowTypes'

interface DistributionViewProps {
  adapters: ChannelAdapterMeta[]
  jobs: DistributionJobItem[]
  workflows: WorkflowTemplateItem[]
  completedRenders: RenderTaskItem[]
  preselectedRenderId: string
  publishKit: PublishKitResult | null
  generatingKit: boolean
  runningWorkflowId: string | null
  submitting: boolean
  onGeneratePublishKit: (renderTaskId: string) => void
  onCreateDistribution: (payload: {
    renderTaskId: string
    adapterName: string
    accountRef: string
    caption: string
    hashtags: string[]
    scheduledAt: string
    delayMinutes: number
  }) => void
  onRunDistributionNow: (jobId: string) => void
  onRunWorkflow: (workflowId: string) => void
  onCreateWorkflow: (payload: {
    name: string
    description: string
    minAiScore: number
    topProductLimit: number
    scriptCountPerProduct: number
    styles: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    voiceProvider: 'auto' | 'edgeTts' | 'offlineSynth'
    autoDistributeAdapter: string
    scheduleDelayMinutes: number
    useWinningGene: boolean
  }) => void
  onDeleteWorkflow: (workflowId: string) => void
}

export function DistributionView({
  adapters,
  jobs,
  workflows,
  completedRenders,
  preselectedRenderId,
  publishKit,
  generatingKit,
  runningWorkflowId,
  submitting,
  onGeneratePublishKit,
  onCreateDistribution,
  onRunDistributionNow,
  onRunWorkflow,
  onCreateWorkflow,
  onDeleteWorkflow,
}: DistributionViewProps) {
  const tableCaptionId = useId()
  const [renderTaskId, setRenderTaskId] = useState(preselectedRenderId)
  const [adapterName, setAdapterName] = useState('localBundleAdapter')
  const [accountRef, setAccountRef] = useState('居家百货主号-01')
  const [caption, setCaption] = useState('高性价比爆款实测分享，限时福利别错过！')
  const [hashtagsText, setHashtagsText] = useState('好物推荐,居家好物,高性价比')
  const [delayMinutes, setDelayMinutes] = useState(0)

  // 新建全自动工作流表单
  const [showAddWf, setShowAddWf] = useState(false)
  const [wfName, setWfName] = useState('')
  const [wfMinScore, setWfMinScore] = useState(82)
  const [wfScriptCount, setWfScriptCount] = useState(2)
  const [wfDelay, setWfDelay] = useState(0)

  useEffect(() => {
    if (preselectedRenderId) {
      setRenderTaskId(preselectedRenderId)
    } else if (!renderTaskId && completedRenders.length > 0) {
      setRenderTaskId(completedRenders[0].id)
    }
  }, [preselectedRenderId, completedRenders, renderTaskId])

  useEffect(() => {
    if (publishKit && publishKit.renderTaskId === renderTaskId) {
      if (publishKit.recommendedTitles[0]) setCaption(publishKit.recommendedTitles[0])
      if (publishKit.recommendedHashtags.length > 0) {
        setHashtagsText(publishKit.recommendedHashtags.join(','))
      }
    }
  }, [publishKit, renderTaskId])

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!renderTaskId) return
    onCreateDistribution({
      renderTaskId,
      adapterName,
      accountRef: accountRef.trim(),
      caption: caption.trim(),
      hashtags: hashtagsText
        .split(/[,，\s]+/)
        .map((t) => t.replace(/^#/, '').trim())
        .filter(Boolean),
      scheduledAt: delayMinutes > 0 ? `${delayMinutes} 分钟后定时执行` : '立即执行',
      delayMinutes,
    })
  }

  const handleCreateWf = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!wfName.trim()) return
    onCreateWorkflow({
      name: wfName.trim(),
      description: `自动筛选 ≥${wfMinScore} 分潜力品 → 注入高 ROI 基因生成 ${wfScriptCount} 条视频 → ${wfDelay > 0 ? `延迟 ${wfDelay} 分钟` : '渲染完毕立即'}自动分发`,
      minAiScore: wfMinScore,
      topProductLimit: 1,
      scriptCountPerProduct: wfScriptCount,
      styles: ['痛点反转', '实测对比'],
      templateId: 'commerceHighlightV1',
      voiceProvider: 'auto',
      autoDistributeAdapter: 'localBundleAdapter',
      scheduleDelayMinutes: wfDelay,
      useWinningGene: true,
    })
    setWfName('')
    setShowAddWf(false)
  }

  return (
    <div className="space-y-6">
      {/* 顶部：可复用全自动工作流模板引擎 */}
      <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Workflow className="h-4 w-4 text-[#ea580c]" />
            <div>
              <h3 className="text-sm font-semibold text-[#141413]">
                可复用全自动带货工作流模板（一键跑完：选品 → 基因裂变 → 批量渲染 → 定时分发）
              </h3>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setShowAddWf((prev) => !prev)}
            className="inline-flex items-center gap-1 rounded-lg border border-[#e4e4df] px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
          >
            <Plus className="h-3.5 w-3.5" />
            新建工作流模板
          </button>
        </div>

        {showAddWf && (
          <form
            onSubmit={handleCreateWf}
            className="mb-4 grid grid-cols-1 gap-3 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3.5 text-xs sm:grid-cols-5"
          >
            <input
              type="text"
              required
              minLength={2}
              placeholder="工作流名称（如：晚间爆品自动出片流）"
              value={wfName}
              onChange={(e) => setWfName(e.target.value)}
              className="merchFieldInput text-xs sm:col-span-2"
            />
            <label className="flex items-center gap-1.5">
              <span className="shrink-0 text-[#62625d]">最低分</span>
              <input
                type="number"
                min={0}
                max={100}
                value={wfMinScore}
                onChange={(e) => setWfMinScore(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <label className="flex items-center gap-1.5">
              <span className="shrink-0 text-[#62625d]">成片数</span>
              <input
                type="number"
                min={1}
                max={6}
                value={wfScriptCount}
                onChange={(e) => setWfScriptCount(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </label>
            <div className="flex items-center gap-2">
              <input
                type="number"
                min={0}
                max={1440}
                value={wfDelay}
                onChange={(e) => setWfDelay(Number(e.target.value))}
                title="分发延迟分钟数"
                placeholder="延迟分钟"
                className="merchFieldInput numTabular text-xs"
              />
              <button
                type="submit"
                className="shrink-0 rounded-lg bg-[#ea580c] px-3 py-2 text-xs font-semibold text-white"
              >
                保存
              </button>
            </div>
          </form>
        )}

        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {workflows.map((wf) => (
            <div
              key={wf.id}
              className="flex flex-col justify-between gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-4"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-[#141413]">{wf.name}</span>
                  <div className="flex items-center gap-2">
                    <span className="numTabular rounded-full bg-white px-2 py-0.5 text-[11px] text-[#62625d] border border-[#e4e4df]">
                      已运行 {wf.runCount} 次
                    </span>
                    <button
                      type="button"
                      aria-label={`删除工作流 ${wf.name}`}
                      onClick={() => onDeleteWorkflow(wf.id)}
                      className="rounded p-1 text-[#a1a1aa] hover:bg-white hover:text-[#b91c1c]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-[#62625d]">{wf.description}</p>
                <div className="mt-2 flex flex-wrap gap-1.5 text-[11px]">
                  <span className="rounded bg-white px-2 py-0.5 border border-[#e4e4df]">
                    选品分 ≥ {wf.minAiScore}
                  </span>
                  <span className="rounded bg-white px-2 py-0.5 border border-[#e4e4df]">
                    每品出片 {wf.scriptCountPerProduct} 条
                  </span>
                  <span className="rounded bg-white px-2 py-0.5 border border-[#e4e4df]">
                    {wf.scheduleDelayMinutes > 0 ? `延迟 ${wf.scheduleDelayMinutes}m 分发` : '渲染完成即发'}
                  </span>
                  {wf.useWinningGene === 1 && (
                    <span className="rounded bg-[#fff4ed] px-2 py-0.5 font-medium text-[#ea580c]">
                      高 ROI 基因反哺
                    </span>
                  )}
                </div>
              </div>

              <button
                type="button"
                disabled={runningWorkflowId === wf.id}
                onClick={() => onRunWorkflow(wf.id)}
                className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#141413] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#2d2d2b] disabled:opacity-50"
              >
                <Play className="h-3.5 w-3.5 text-[#fb923c]" />
                {runningWorkflowId === wf.id ? '正在触发全自动流水线...' : '一键运行此工作流'}
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* 中部：渠道插件协议 + 新建定时分发任务表单 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="space-y-3 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-5">
          <div className="flex items-center gap-2">
            <Plug className="h-4 w-4 text-[#ea580c]" />
            <h3 className="text-sm font-semibold text-[#141413]">已注册标准渠道插件（Adapter SDK）</h3>
          </div>
          <p className="text-xs text-[#62625d]">
            外部渠道统一遵循{' '}
            <code className="rounded bg-[#fafaf8] px-1 py-0.5 font-mono">BaseChannelAdapter</code>{' '}
            接口，后台守护调度器支持幂等防重与失败指数退避重试（最多 3 次）。
          </p>

          <div className="space-y-2.5 pt-1">
            {adapters.map((adp) => (
              <div
                key={adp.name}
                className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5 text-xs"
              >
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#141413]">{adp.displayName}</span>
                  <span className="rounded-full border border-[#e4e4df] bg-white px-2 py-0.5 font-mono text-[10px] text-[#62625d]">
                    v{adp.version}
                  </span>
                </div>
                <div className="mt-0.5 font-mono text-[11px] text-[#ea580c]">{adp.name}</div>
                <p className="mt-1.5 leading-relaxed text-[#62625d]">{adp.description}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#141413]">新建成片定时分发 / 归档任务</h3>
              <p className="mt-0.5 text-xs text-[#62625d]">
                支持 AI 自动生成 3 组高点击标题与话题标签，并支持延迟 N 分钟后台持久化定时触发。
              </p>
            </div>
            <button
              type="button"
              disabled={!renderTaskId || generatingKit}
              onClick={() => onGeneratePublishKit(renderTaskId)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#fed7aa] bg-[#fff4ed] px-3 py-1.5 text-xs font-semibold text-[#c2410c] hover:bg-[#ffedd5] disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {generatingKit ? '正在生成文案...' : 'AI 自动生成标题与标签'}
            </button>
          </div>

          {publishKit && publishKit.renderTaskId === renderTaskId && (
            <div className="mt-3 space-y-1.5 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3 text-xs">
              <div className="font-semibold text-[#9a3412]">
                AI 推荐标题（点击任一条快速选用） · 挂品卡：{publishKit.productAnchorSummary}
              </div>
              <div className="flex flex-col gap-1">
                {publishKit.recommendedTitles.map((t, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setCaption(t)}
                    className="rounded-lg border border-[#e4e4df] bg-white px-2.5 py-1.5 text-left text-xs text-[#141413] hover:border-[#ea580c]"
                  >
                    备选 #{i + 1}：{t}
                  </button>
                ))}
              </div>
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="dist-render" className="mb-1 block text-xs font-medium text-[#62625d]">
                  选择已渲染成片
                </label>
                <select
                  id="dist-render"
                  required
                  value={renderTaskId}
                  onChange={(e) => setRenderTaskId(e.target.value)}
                  className="merchFieldInput text-xs"
                >
                  {completedRenders.length === 0 ? (
                    <option value="">暂无已完成的 MP4 成片</option>
                  ) : (
                    completedRenders.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.id}（{r.templateId} · {r.qcReport?.durationSec ?? '-'}s）
                      </option>
                    ))
                  )}
                </select>
              </div>

              <div>
                <label htmlFor="dist-adapter" className="mb-1 block text-xs font-medium text-[#62625d]">
                  目标渠道插件
                </label>
                <select
                  id="dist-adapter"
                  value={adapterName}
                  onChange={(e) => setAdapterName(e.target.value)}
                  className="merchFieldInput text-xs"
                >
                  {adapters.map((a) => (
                    <option key={a.name} value={a.name}>
                      {a.displayName} ({a.name})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label htmlFor="dist-acc" className="mb-1 block text-xs font-medium text-[#62625d]">
                  账号标识 / Webhook URL
                </label>
                <input
                  id="dist-acc"
                  type="text"
                  required
                  value={accountRef}
                  onChange={(e) => setAccountRef(e.target.value)}
                  className="merchFieldInput text-xs"
                />
                <div className="merchFieldError">请输入目标账号标识或 Webhook 地址。</div>
              </div>

              <div>
                <label htmlFor="dist-delay" className="mb-1 block text-xs font-medium text-[#62625d]">
                  定时延迟分钟数（0 = 立即执行）
                </label>
                <input
                  id="dist-delay"
                  type="number"
                  min={0}
                  max={10080}
                  value={delayMinutes}
                  onChange={(e) => setDelayMinutes(Number(e.target.value))}
                  className="merchFieldInput numTabular text-xs"
                />
              </div>
            </div>

            <div>
              <label htmlFor="dist-caption" className="mb-1 block text-xs font-medium text-[#62625d]">
                发布标题文案
              </label>
              <input
                id="dist-caption"
                type="text"
                required
                minLength={2}
                value={caption}
                onChange={(e) => setCaption(e.target.value)}
                className="merchFieldInput text-xs"
              />
              <div className="merchFieldError">请输入至少 2 个字的标题文案。</div>
            </div>

            <div>
              <label htmlFor="dist-tags" className="mb-1 block text-xs font-medium text-[#62625d]">
                话题标签（逗号分隔）
              </label>
              <input
                id="dist-tags"
                type="text"
                value={hashtagsText}
                onChange={(e) => setHashtagsText(e.target.value)}
                className="merchFieldInput text-xs"
              />
            </div>

            <div className="flex justify-end pt-1">
              <button
                type="submit"
                disabled={submitting || !renderTaskId}
                className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
              >
                {delayMinutes > 0 ? <Clock className="h-3.5 w-3.5" /> : <Send className="h-3.5 w-3.5" />}
                {submitting
                  ? '正在提交调度...'
                  : delayMinutes > 0
                    ? `加入 ${delayMinutes} 分钟后定时队列`
                    : '提交并立即执行分发'}
              </button>
            </div>
          </form>
        </section>
      </div>

      {/* 底部：分发与定时调度记录表 */}
      <div tabIndex={0} role="region" aria-labelledby={tableCaptionId} className="tableWrapper">
        <table className="merchTable">
          <caption id={tableCaptionId}>
            分发与后台定时调度记录（共 {jobs.length} 条 · 内置幂等防重与退避重试）
          </caption>
          <thead>
            <tr>
              <th scope="col">任务 ID / 调度计划</th>
              <th scope="col">关联成片</th>
              <th scope="col">渠道插件</th>
              <th scope="col">状态 / 重试</th>
              <th scope="col">执行回执</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            {jobs.length === 0 ? (
              <tr>
                <td colSpan={6} className="py-8 text-center text-xs text-[#62625d]">
                  暂无分发记录，请在上方一键运行工作流或手动创建定时分发任务。
                </td>
              </tr>
            ) : (
              jobs.map((job) => (
                <tr key={job.id}>
                  <th scope="row" className="text-xs text-[#141413]">
                    <div className="font-mono font-semibold">{job.id}</div>
                    <div className="mt-0.5 text-[11px] font-normal text-[#62625d]">
                      {job.scheduledAt}
                    </div>
                  </th>
                  <td data-label="关联成片" className="font-mono text-xs text-[#62625d]">
                    {job.renderTaskId}
                  </td>
                  <td data-label="渠道插件" className="font-mono text-xs text-[#ea580c]">
                    {job.adapterName}
                  </td>
                  <td data-label="状态 / 重试">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        job.status === 'published'
                          ? 'bg-[#dcfce7] text-[#15803d]'
                          : job.status === 'failed'
                            ? 'bg-[#fee2e2] text-[#b91c1c]'
                            : 'bg-[#fff4ed] text-[#c2410c]'
                      }`}
                    >
                      {job.status}
                    </span>
                    {(job.retryCount ?? 0) > 0 && (
                      <span className="numTabular ml-1.5 text-[11px] text-[#62625d]">
                        重试 {job.retryCount}/{job.maxRetries ?? 3}
                      </span>
                    )}
                  </td>
                  <td data-label="执行回执" className="text-xs text-[#62625d]">
                    {String(job.resultDetail?.message ?? job.externalPostId ?? '-')}
                  </td>
                  <td data-label="操作">
                    {job.status === 'scheduled' || job.status === 'retrying' ? (
                      <button
                        type="button"
                        onClick={() => onRunDistributionNow(job.id)}
                        className="rounded-lg border border-[#e4e4df] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#141413] hover:bg-[#efefeb]"
                      >
                        立即触发
                      </button>
                    ) : (
                      <span className="font-mono text-[11px] text-[#a1a1aa]">
                        {job.externalPostId ?? '-'}
                      </span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}
