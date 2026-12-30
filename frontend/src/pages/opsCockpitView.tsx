/** V2 页面 01：今日作战台（待审片、各账号今日排期饱和度与断更预警、爆款一键追裂） */

import { AlertTriangle, CalendarCheck, Clapperboard, Flame, PlayCircle, Rocket, Sparkles } from 'lucide-react'
import type { NavRouteId } from '../components/workspaceShell'
import type { OpsCockpitOverview } from '../types/v2Types'

interface OpsCockpitViewProps {
  cockpit: OpsCockpitOverview | undefined
  loading: boolean
  forkingId: string | null
  startingDemo?: boolean
  onNavigate: (tab: NavRouteId) => void
  onForkWinner: (videoVariantId: string) => void
  onStartOfflineDemo: () => Promise<void>
}

export function OpsCockpitView({
  cockpit,
  loading,
  forkingId,
  startingDemo = false,
  onNavigate,
  onForkWinner,
  onStartOfflineDemo,
}: OpsCockpitViewProps) {
  return (
    <div className="space-y-6">
      {/* D6–D7：首次使用双入口（180 秒免 Key 离线试做 vs 用我的素材） */}
      <section className="rounded-2xl border border-[#e4e4df] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <span className="rounded-md bg-[#141413] px-2 py-0.5 font-mono text-[10px] font-semibold text-[#fb923c]">
                V3.1 首次闭环
              </span>
              <h2 className="text-sm font-bold text-[#141413]">
                从第一条成片到可信复盘：零 API Key 离线试做或导入你的实拍素材
              </h2>
            </div>
            <p className="mt-1 text-xs text-[#62625d]">
              离线试做会自动准备独立隔离的「保温杯演示空间」（3 个差异开头 + 公共主体），不发起任何外网付费请求，也不污染正式经营统计。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              disabled={startingDemo}
              onClick={() => void onStartOfflineDemo()}
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {startingDemo ? '正在生成离线保温杯演示素材...' : '试做一条（免 Key 离线 3 版对照）'}
            </button>
            <button
              type="button"
              onClick={() => onNavigate('campaigns')}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#d6d6d0] bg-[#fafaf8] px-4 py-2 text-xs font-semibold text-[#141413] transition hover:bg-[#f0f0ec]"
            >
              <Clapperboard className="h-3.5 w-3.5 text-[#ea580c]" />
              用我的素材（新建真实项目）
            </button>
          </div>
        </div>
      </section>

      {/* 顶部核心作战状态 KPI */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>待高速审片成片</span>
            <PlayCircle className="h-4 w-4 text-[#ea580c]" />
          </div>
          <div className="mt-3 flex items-baseline justify-between">
            <span className="numTabular text-3xl font-bold text-[#141413]">
              {loading ? '-' : (cockpit?.pendingReviewCount ?? 0)}
            </span>
            <button
              type="button"
              onClick={() => onNavigate('review')}
              className="rounded-lg bg-[#fff4ed] px-2.5 py-1 text-xs font-semibold text-[#c2410c] hover:bg-[#ffedd5]"
            >
              立即去审片 →
            </button>
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">
            已过审待排期 <strong className="numTabular text-[#15803d]">{cockpit?.approvedReadyCount ?? 0}</strong> 条
            {(cockpit?.activeRenderingCount ?? 0) > 0 && ` · ${cockpit?.activeRenderingCount} 条渲染中`}
          </p>
        </div>

        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>今日已排期 / 日更目标</span>
            <CalendarCheck className="h-4 w-4 text-[#15803d]" />
          </div>
          <div className="numTabular mt-3 flex items-baseline gap-1.5">
            <span className="text-3xl font-bold text-[#141413]">
              {loading ? '-' : (cockpit?.todayScheduledCount ?? 0)}
            </span>
            <span className="text-sm text-[#62625d]">/ {cockpit?.todayTargetTotal ?? 0} 条</span>
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">跨账号按黄金流量时段错峰排布</p>
        </div>

        <div
          className={`rounded-2xl border p-5 ${
            (cockpit?.shortageAccountCount ?? 0) > 0
              ? 'border-[#fed7aa] bg-[#fffaf5]'
              : 'border-[#e4e4df] bg-white'
          }`}
        >
          <div className="flex items-center justify-between text-xs font-medium text-[#c2410c]">
            <span>今日账号断更预警</span>
            <AlertTriangle className="h-4 w-4" />
          </div>
          <div className="numTabular mt-3 text-3xl font-bold text-[#ea580c]">
            {loading ? '-' : (cockpit?.shortageAccountCount ?? 0)}
            <span className="ml-1 text-sm font-normal text-[#9a3412]">个号缺片</span>
          </div>
          <p className="mt-1.5 text-xs text-[#9a3412]">建议在单品混剪车间一键补足库存</p>
        </div>

        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>已锁定高转化爆款成片</span>
            <Flame className="h-4 w-4 text-[#ea580c]" />
          </div>
          <div className="numTabular mt-3 text-3xl font-bold text-[#141413]">
            {loading ? '-' : (cockpit?.winnerVideoCount ?? 0)}
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">有效 ROAS ≥ 3.5 或 3s 停留 ≥ 40%（已隔离演示与无投放）</p>
        </div>
      </section>

      {/* 下半区：各账号今日排期饱和度 + 高 ROI 爆款一键追裂 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#141413]">矩阵账号今日排期饱和度</h2>
              <p className="text-xs text-[#62625d]">每个号按专属人设与绑定的语音模型独立出片</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('campaigns')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
            >
              <Clapperboard className="h-3.5 w-3.5 text-[#fb923c]" />
              去批量混剪补片
            </button>
          </div>

          <div className="space-y-3">
            {(cockpit?.accountProgress ?? []).map((acc) => {
              const ratio = Math.min(100, Math.round((acc.todayScheduled / Math.max(acc.dailyTarget, 1)) * 100))
              return (
                <div
                  key={acc.accountId}
                  className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="text-sm font-semibold text-[#141413]">{acc.accountName}</span>
                      <span className="ml-2 rounded bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#62625d] border border-[#e4e4df]">
                        {acc.ttsLabel}
                      </span>
                    </div>
                    <span
                      className={`numTabular rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                        acc.shortage === 0
                          ? 'bg-[#dcfce7] text-[#15803d]'
                          : 'bg-[#fff4ed] text-[#c2410c]'
                      }`}
                    >
                      {acc.todayScheduled} / {acc.dailyTarget} 条
                      {acc.shortage > 0 ? `（缺 ${acc.shortage} 条）` : ' 已满'}
                    </span>
                  </div>

                  <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-[#e4e4df]">
                    <div
                      className={`h-full rounded-full transition-all ${
                        acc.shortage === 0 ? 'bg-[#15803d]' : 'bg-[#ea580c]'
                      }`}
                      style={{ width: `${ratio}%` }}
                    />
                  </div>
                  <div className="mt-2 flex items-center justify-between text-[11px] text-[#62625d]">
                    <span>垂类：{acc.niche}</span>
                    <span className="font-mono">黄金时段：{acc.timeSlots.join(' / ')}</span>
                  </div>
                </div>
              )
            })}
          </div>
        </section>

        {/* 右侧：爆款视频追裂榜 */}
        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-6">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[#141413]">跑出数据的单视频 — 一键追裂爆款</h2>
              <p className="text-xs text-[#62625d]">
                锁定原爆款开场镜头与高停留钩子，自动替换中后段镜头生成去重追投版
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('attribution')}
              className="text-xs font-semibold text-[#ea580c] hover:underline"
            >
              全部复盘台账 →
            </button>
          </div>

          {(cockpit?.topWinners?.length ?? 0) === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#e4e4df] bg-[#fafaf8] py-12 text-center">
              <Sparkles className="mb-2 h-7 w-7 text-[#a1a1aa]" />
              <p className="text-sm font-medium text-[#141413]">暂无已回流的单视频效果数据</p>
              <p className="mt-1 max-w-sm text-xs text-[#62625d]">
                在「03 单品混剪车间」出片并过审排期后，将平台导出的作品报表 CSV 拖入「05 复盘与追裂」，跑出高 ROI 的视频会自动出现在这里。
              </p>
              <button
                type="button"
                onClick={() => onNavigate('campaigns')}
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-[#ea580c] px-4 py-2 text-xs font-semibold text-white hover:bg-[#c2410c]"
              >
                <Rocket className="h-3.5 w-3.5" />
                进入单品分桶混剪车间
              </button>
            </div>
          ) : (
            <div className="space-y-2.5">
              {cockpit?.topWinners.map((w) => (
                <div
                  key={w.videoVariantId}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    {w.coverUrl ? (
                      <img
                        src={w.coverUrl}
                        alt={w.title}
                        className="h-14 w-9 shrink-0 rounded-lg object-cover border border-[#e4e4df]"
                      />
                    ) : (
                      <div className="h-14 w-9 shrink-0 rounded-lg bg-[#e4e4df]" />
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="rounded bg-[#141413] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#fb923c]">
                          {w.trackingCode}
                        </span>
                        <span className="truncate text-xs font-semibold text-[#141413]">
                          {w.title}
                        </span>
                      </div>
                      <div className="numTabular mt-1 flex flex-wrap gap-2 text-[11px] text-[#62625d]">
                        <span>{w.accountName}</span>
                        <span>3s停留 {w.hookRetention3s}%</span>
                        <span>成交 {w.orders}单</span>
                        <span>GMV ¥{w.gmv}</span>
                        <span className="font-bold text-[#15803d]">
                          {(w as { roas?: number | null; roasReason?: string }).roas != null
                            ? `ROAS ${(w as { roas?: number | null }).roas}`
                            : (w as { roasReason?: string }).roasReason || '无投放'}
                        </span>
                      </div>
                    </div>
                  </div>

                  <button
                    type="button"
                    disabled={forkingId === w.videoVariantId}
                    onClick={() => onForkWinner(w.videoVariantId)}
                    className="shrink-0 rounded-lg bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    {forkingId === w.videoVariantId ? '追裂中...' : '一键追裂 3 条'}
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
