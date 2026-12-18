/** V2 页面 04：高速审片工作台（键盘快捷键秒审）& 账号×黄金时段错峰排期日历（防撞车+目录打包导出） */

import { useEffect, useState } from 'react'
import {
  Check,
  ChevronDown,
  ChevronUp,
  FolderOutput,
  RotateCcw,
  ShieldCheck,
  Sparkles,
  Trash2,
  Wrench,
  XCircle,
} from 'lucide-react'
import type {
  AccountProfileItem,
  ScheduleSlotItem,
  VideoVariantItem,
} from '../types/v2Types'

interface ReviewScheduleViewProps {
  mode: 'review' | 'calendar'
  variants: VideoVariantItem[]
  accounts: AccountProfileItem[]
  scheduleSlots: ScheduleSlotItem[]
  busyAutoFill: boolean
  busyExport: boolean
  busyRepairId?: string | null
  onReviewVariant: (
    variantId: string,
    reviewStatus: 'pending' | 'approved' | 'rejected' | 'discarded',
    reviewNote: string,
  ) => void
  onRepairVariant?: (variantId: string, humanFeedback?: string) => void
  onAutoFillSchedule: () => void
  onDeleteSlot: (slotId: string) => void
  onExportTodayBundles: (publishDate?: string) => void
}

const REJECT_REASONS = ['前3秒钩子弱', '口播节奏偏慢', '镜头与文案不贴合', '字幕需微调']

function buildNext7Days(): string[] {
  const list: string[] = []
  const now = new Date()
  for (let i = 0; i < 7; i += 1) {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + i)
    const y = d.getFullYear()
    const m = String(d.getMonth() + 1).padStart(2, '0')
    const day = String(d.getDate()).padStart(2, '0')
    list.push(`${y}-${m}-${day}`)
  }
  return list
}

export function ReviewScheduleView({
  mode,
  variants,
  accounts,
  scheduleSlots,
  busyAutoFill,
  busyExport,
  busyRepairId,
  onReviewVariant,
  onRepairVariant,
  onAutoFillSchedule,
  onDeleteSlot,
  onExportTodayBundles,
}: ReviewScheduleViewProps) {
  const [statusFilter, setStatusFilter] = useState<'pending' | 'approved' | 'rejected' | 'all'>('pending')
  const [activeIndex, setActiveIndex] = useState(0)
  const [rejectNote, setRejectNote] = useState('')

  const completedVariants = variants.filter((v) => v.renderStatus === 'completed')
  const reviewQueue = completedVariants.filter((v) =>
    statusFilter === 'all' ? true : v.reviewStatus === statusFilter,
  )
  const safeIndex = Math.min(activeIndex, Math.max(reviewQueue.length - 1, 0))
  const currentVideo = reviewQueue[safeIndex]

  const accMap = Object.fromEntries(accounts.map((a) => [a.id, a]))
  const variantMap = Object.fromEntries(variants.map((v) => [v.id, v]))
  const days = buildNext7Days()

  // 键盘高速审片快捷键（↑/↓ 切条，A 一键过审，R 打回，D 淘汰）
  useEffect(() => {
    if (mode !== 'review' || !currentVideo) return
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null
      if (target && ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName)) return

      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setActiveIndex((prev) => Math.min(prev + 1, Math.max(reviewQueue.length - 1, 0)))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setActiveIndex((prev) => Math.max(prev - 1, 0))
      } else if (e.key.toLowerCase() === 'a') {
        e.preventDefault()
        onReviewVariant(currentVideo.id, 'approved', '')
      } else if (e.key.toLowerCase() === 'r') {
        e.preventDefault()
        onReviewVariant(currentVideo.id, 'rejected', rejectNote || '运营快捷打回优化')
      } else if (e.key.toLowerCase() === 'd') {
        e.preventDefault()
        onReviewVariant(currentVideo.id, 'discarded', '审片淘汰')
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [mode, currentVideo, reviewQueue.length, rejectNote, onReviewVariant])

  const pendingCount = completedVariants.filter((v) => v.reviewStatus === 'pending').length
  const approvedCount = completedVariants.filter((v) => v.reviewStatus === 'approved').length

  return (
    <div className="space-y-4">
      {/* 紧凑单行过滤与操作条（不再重复堆叠二级导航） */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e4e4de] bg-white px-4 py-2.5">
        {mode === 'review' ? (
          <>
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {(
                [
                  ['pending', `待审 (${pendingCount})`],
                  ['approved', `已过审 (${approvedCount})`],
                  ['rejected', '已打回'],
                  ['all', `全部 (${completedVariants.length})`],
                ] as const
              ).map(([val, label]) => (
                <button
                  key={val}
                  type="button"
                  onClick={() => {
                    setStatusFilter(val)
                    setActiveIndex(0)
                  }}
                  className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                    statusFilter === val
                      ? 'bg-[#141413] font-semibold text-white'
                      : 'text-[#62625d] hover:bg-[#f5f5f2] hover:text-[#141413]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
            <span className="hidden text-[11px] text-[#62625d] sm:inline">
              快捷键：<kbd className="rounded bg-[#f5f5f2] px-1.5 py-0.5 font-mono">↑↓</kbd> 切条 ·{' '}
              <kbd className="rounded bg-[#f5f5f2] px-1.5 py-0.5 font-mono">A</kbd> 过审 ·{' '}
              <kbd className="rounded bg-[#f5f5f2] px-1.5 py-0.5 font-mono">R</kbd> 打回 ·{' '}
              <kbd className="rounded bg-[#f5f5f2] px-1.5 py-0.5 font-mono">D</kbd> 淘汰
            </span>
          </>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3 text-xs text-[#62625d]">
              <span>
                已过审待排池：<strong className="numTabular text-[#15803d]">{approvedCount}</strong> 条
              </span>
              <span>·</span>
              <span>
                未来 7 天已排槽位：<strong className="numTabular text-[#141413]">{scheduleSlots.length}</strong> 个
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                disabled={busyAutoFill || approvedCount === 0}
                onClick={onAutoFillSchedule}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#ea580c] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {busyAutoFill ? '智能填槽中...' : '一键智能错峰填槽'}
              </button>
              <button
                type="button"
                disabled={busyExport || scheduleSlots.length === 0}
                onClick={() => onExportTodayBundles()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
              >
                <FolderOutput className="h-3.5 w-3.5 text-[#fb923c]" />
                {busyExport ? '打包导出中...' : '按账号目录打包导出发布包'}
              </button>
            </div>
          </>
        )}
      </div>

      {/* ================= 子视图 A：高速审片室 ================= */}
      {mode === 'review' && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* 左侧：大屏 9:16 连播播放器 */}
          <section className="flex flex-col items-center rounded-2xl border border-[#e4e4df] bg-[#141413] p-5 text-white lg:col-span-5">
            {currentVideo && currentVideo.videoUrl ? (
              <>
                <div className="mb-3 flex w-full items-center justify-between text-xs text-white/80">
                  <span className="font-mono text-[#fb923c]">
                    {currentVideo.trackingCode} · 第 {safeIndex + 1} / {reviewQueue.length} 条
                  </span>
                  <div className="flex gap-1">
                    <button
                      type="button"
                      disabled={safeIndex <= 0}
                      onClick={() => setActiveIndex((p) => Math.max(0, p - 1))}
                      className="rounded bg-white/10 p-1 hover:bg-white/20 disabled:opacity-40"
                    >
                      <ChevronUp className="h-4 w-4" />
                    </button>
                    <button
                      type="button"
                      disabled={safeIndex >= reviewQueue.length - 1}
                      onClick={() => setActiveIndex((p) => Math.min(reviewQueue.length - 1, p + 1))}
                      className="rounded bg-white/10 p-1 hover:bg-white/20 disabled:opacity-40"
                    >
                      <ChevronDown className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                <div className="aspect-[9/16] w-full max-w-[300px] overflow-hidden rounded-2xl bg-black shadow-2xl">
                  <video
                    key={currentVideo.id}
                    src={currentVideo.videoUrl}
                    poster={currentVideo.coverUrl ?? undefined}
                    controls
                    autoPlay
                    loop
                    playsInline
                    className="h-full w-full object-cover"
                  />
                </div>

                <p className="mt-3 text-[11px] text-white/60">
                  键盘快捷键：<kbd className="rounded bg-white/15 px-1.5 py-0.5">↑</kbd>{' '}
                  <kbd className="rounded bg-white/15 px-1.5 py-0.5">↓</kbd> 切条 ·{' '}
                  <kbd className="rounded bg-white/15 px-1.5 py-0.5">A</kbd> 过审 ·{' '}
                  <kbd className="rounded bg-white/15 px-1.5 py-0.5">R</kbd> 打回 ·{' '}
                  <kbd className="rounded bg-white/15 px-1.5 py-0.5">D</kbd> 淘汰
                </p>
              </>
            ) : (
              <div className="flex h-96 flex-col items-center justify-center text-center text-xs text-white/60">
                <Check className="mb-2 h-8 w-8 text-[#22c55e]" />
                当前筛选下已全部审片完毕！
              </div>
            )}
          </section>

          {/* 右侧：成片基因、口播核对与一键审片按钮 */}
          <section className="space-y-4 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-7">
            {currentVideo ? (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-[#141413]">{currentVideo.title}</h3>
                      {currentVideo.parentWinnerId && (
                        <span className="rounded-full bg-[#fff4ed] px-2 py-0.5 text-[11px] font-semibold text-[#ea580c]">
                          爆款追裂衍生版
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-[#62625d]">
                      归属账号：
                      <strong className="text-[#141413]">
                        {accMap[currentVideo.accountId]?.name ?? currentVideo.accountId}
                      </strong>{' '}
                      · 版式 <span className="font-mono">{currentVideo.templateId}</span> · 唯一指纹{' '}
                      <span className="font-mono">{currentVideo.combinationHash}</span>
                    </p>
                  </div>
                  <span className="rounded-full bg-[#fafaf8] px-2.5 py-1 font-mono text-xs font-semibold text-[#141413] border border-[#e4e4df]">
                    {currentVideo.qcReport?.resolution ?? '-'} · {currentVideo.qcReport?.durationSec ?? '-'}s
                  </span>
                </div>

                {/* 去重微扰动与语音引擎透明披露 */}
                <div className="flex flex-wrap gap-2 text-[11px]">
                  <span className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-2.5 py-1">
                    变速 {currentVideo.perturbConfig?.speedFactor ?? 1}x
                  </span>
                  <span className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-2.5 py-1">
                    微缩放 {currentVideo.perturbConfig?.zoomFactor ?? 1}x
                  </span>
                  <span className="rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-2.5 py-1 text-[#15803d]">
                    {currentVideo.qcReport?.audioSync ?? '多厂商 TTS 对齐'}
                  </span>
                  <span
                    className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 font-semibold ${
                      currentVideo.harnessStatus === 'passed'
                        ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                        : currentVideo.harnessStatus === 'repaired'
                          ? 'border-[#fed7aa] bg-[#fff4ed] text-[#c2410c]'
                          : currentVideo.harnessStatus === 'needsAttention'
                            ? 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                            : 'border-[#e4e4df] bg-[#fafaf8] text-[#62625d]'
                    }`}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Harness{' '}
                    {currentVideo.harnessStatus === 'passed'
                      ? '一次过检'
                      : currentVideo.harnessStatus === 'repaired'
                        ? `自愈达标(${currentVideo.repairAttempts ?? 0}轮)`
                        : currentVideo.harnessStatus === 'needsAttention'
                          ? '待修复'
                          : '未检'}{' '}
                    · {(currentVideo.harnessScore ?? currentVideo.qcReport?.harnessScore ?? 0).toFixed(1)}分
                  </span>
                  {onRepairVariant && (
                    <button
                      type="button"
                      disabled={busyRepairId === currentVideo.id}
                      onClick={() => onRepairVariant(currentVideo.id)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#fed7aa] bg-[#fff4ed] px-2.5 py-1 font-semibold text-[#c2410c] hover:bg-[#ffedd5] disabled:opacity-50"
                    >
                      <Wrench className="h-3 w-3" />
                      {busyRepairId === currentVideo.id ? '自动自愈重渲中...' : '触发 Harness 自愈'}
                    </button>
                  )}
                </div>

                {/* 逐分镜口播文案核对 */}
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-[#62625d]">本条分镜口播与发布文案</div>
                  <div className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs">
                    <div className="font-semibold text-[#141413]">标题：{currentVideo.publishCaption}</div>
                    <div className="mt-1 text-[11px] text-[#ea580c]">
                      {(currentVideo.publishHashtags || []).map((t) => `#${t}`).join(' ')}
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {(currentVideo.scenesDsl?.scenes ?? []).map((sc, idx) => (
                      <div
                        key={idx}
                        className="rounded-xl border border-[#e4e4df] bg-white p-2.5 text-xs"
                      >
                        <div className="font-semibold text-[#ea580c]">
                          0{idx + 1} · {sc.headline}
                        </div>
                        <p className="mt-1 leading-relaxed text-[#141413]">{sc.narration}</p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* 打回原因快选 + 审片三大决策按钮 */}
                <div className="space-y-3 border-t border-[#e4e4df] pt-4">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-xs text-[#62625d]">打回快捷标签：</span>
                    {REJECT_REASONS.map((r) => (
                      <button
                        key={r}
                        type="button"
                        onClick={() => setRejectNote(r)}
                        className={`rounded-full border px-2.5 py-0.5 text-[11px] ${
                          rejectNote === r
                            ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#c2410c]'
                            : 'border-[#e4e4df] bg-[#fafaf8] text-[#62625d]'
                        }`}
                      >
                        {r}
                      </button>
                    ))}
                  </div>
                  <input
                    type="text"
                    value={rejectNote}
                    onChange={(e) => setRejectNote(e.target.value)}
                    placeholder="可选：填写审片修改意见（打回时自动保存）"
                    className="merchFieldInput text-xs"
                  />

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
                    <button
                      type="button"
                      onClick={() => {
                        onReviewVariant(currentVideo.id, 'approved', '')
                        setRejectNote('')
                      }}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#15803d] py-3 text-xs font-semibold text-white hover:bg-[#166534]"
                    >
                      <Check className="h-4 w-4" />
                      过审入排期 (A)
                    </button>

                    {onRepairVariant && (
                      <button
                        type="button"
                        disabled={busyRepairId === currentVideo.id}
                        onClick={() => {
                          const fb = rejectNote.trim() || '前3秒钩子弱，提升开场吸引力与节奏'
                          onRepairVariant(currentVideo.id, fb)
                          setRejectNote('')
                        }}
                        className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#ea580c] py-3 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                      >
                        <Wrench className="h-4 w-4" />
                        {busyRepairId === currentVideo.id ? '定向自愈中...' : '按批注定向自愈'}
                      </button>
                    )}

                    <button
                      type="button"
                      onClick={() => {
                        onReviewVariant(
                          currentVideo.id,
                          'rejected',
                          rejectNote.trim() || '需微调画面或口播',
                        )
                        setRejectNote('')
                      }}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#fed7aa] bg-[#fff4ed] py-3 text-xs font-semibold text-[#c2410c] hover:bg-[#ffedd5]"
                    >
                      <RotateCcw className="h-4 w-4" />
                      打回优化 (R)
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        onReviewVariant(currentVideo.id, 'discarded', rejectNote.trim() || '审片淘汰')
                        setRejectNote('')
                      }}
                      className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-[#fecaca] bg-[#fef2f2] py-3 text-xs font-semibold text-[#b91c1c] hover:bg-[#fee2e2]"
                    >
                      <XCircle className="h-4 w-4" />
                      淘汰丢弃 (D)
                    </button>
                  </div>
                </div>
              </>
            ) : (
              <div className="py-12 text-center text-xs text-[#62625d]">
                暂无对应状态的成片，可切换筛选标签或去「03 单品混剪车间」继续批量生产。
              </div>
            )}
          </section>
        </div>
      )}

      {/* ================= 子视图 B：账号 × 未来 7 天错峰排期日历 ================= */}
      {mode === 'calendar' && (
        <div className="overflow-x-auto rounded-2xl border border-[#e4e4df] bg-white p-4">
          <table className="w-full min-w-[820px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[#e4e4df] bg-[#fafaf8] text-[#62625d]">
                <th className="w-44 p-3 font-semibold">矩阵账号 / 黄金时段</th>
                {days.map((d, idx) => (
                  <th key={d} className="numTabular p-3 font-semibold">
                    {idx === 0 ? `今日 (${d.slice(5)})` : d.slice(5)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {accounts.map((acc) => (
                <tr key={acc.id} className="border-b border-[#e4e4df] align-top">
                  <th className="p-3 font-semibold text-[#141413]">
                    <div>{acc.name}</div>
                    <div className="mt-1 font-mono text-[10px] font-normal text-[#62625d]">
                      {(acc.timeSlots || []).join(' / ')}
                    </div>
                  </th>
                  {days.map((dayStr) => {
                    const cellSlots = scheduleSlots.filter(
                      (s) => s.accountId === acc.id && s.publishDate === dayStr,
                    )
                    return (
                      <td key={dayStr} className="p-2">
                        <div className="space-y-1.5">
                          {cellSlots.length === 0 ? (
                            <div className="rounded-lg border border-dashed border-[#e4e4df] py-4 text-center text-[10px] text-[#a1a1aa]">
                              空闲槽位
                            </div>
                          ) : (
                            cellSlots.map((slot) => {
                              const vid = variantMap[slot.videoVariantId]
                              return (
                                <div
                                  key={slot.id}
                                  className={`rounded-lg border p-2 ${
                                    slot.status === 'exported'
                                      ? 'border-[#bbf7d0] bg-[#f0fdf4]'
                                      : 'border-[#fed7aa] bg-[#fffaf5]'
                                  }`}
                                >
                                  <div className="flex items-center justify-between gap-1">
                                    <span className="numTabular font-mono text-[10px] font-bold text-[#ea580c]">
                                      {slot.timeSlot}
                                    </span>
                                    <button
                                      type="button"
                                      onClick={() => onDeleteSlot(slot.id)}
                                      aria-label="取消排期"
                                      className="text-[#a1a1aa] hover:text-[#b91c1c]"
                                    >
                                      <Trash2 className="h-3 w-3" />
                                    </button>
                                  </div>
                                  <div className="mt-0.5 truncate font-semibold text-[#141413]">
                                    {vid?.trackingCode ?? slot.videoVariantId.slice(0, 8)}
                                  </div>
                                  <div className="truncate text-[10px] text-[#62625d]">
                                    {vid?.title ?? '已排期成片'}
                                  </div>
                                  <div className="mt-1 text-[9px] font-semibold text-[#15803d]">
                                    {slot.status === 'exported' ? '已打包导出 ✓' : '待导出'}
                                  </div>
                                </div>
                              )
                            })
                          )}
                        </div>
                      </td>
                    )
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
