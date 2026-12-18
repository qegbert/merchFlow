/** 总览工作台视图：核心经营/工程 KPI、FFmpeg 滤镜能力自检与最新成片快览 */

import { Activity, CheckCircle2, Clapperboard, Cpu, Film, Layers, Play, Rocket } from 'lucide-react'
import type { DashboardOverview } from '../types/merchFlowTypes'

interface DashboardViewProps {
  overview: DashboardOverview | undefined
  loading: boolean
  onOpenQuickLaunch: () => void
  onNavigateTab: (tab: 'products' | 'viral' | 'studio' | 'distribution') => void
}

export function DashboardView({
  overview,
  loading,
  onOpenQuickLaunch,
  onNavigateTab,
}: DashboardViewProps) {
  const ffmpeg = overview?.ffmpegCapabilities

  return (
    <div className="space-y-6">
      {/* 顶部行动区 */}
      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-[#e4e4df] bg-white p-6 md:flex-row md:items-center">
        <div className="space-y-1.5">
          <div className="inline-flex items-center gap-2 rounded-full border border-[#fed7aa] bg-[#fff4ed] px-3 py-1 text-xs font-semibold text-[#c2410c]">
            <Activity className="h-3.5 w-3.5" />
            Pure FFmpeg FilterGraph Engine · V1.0 MVP
          </div>
          <h2 className="text-xl font-bold tracking-tight text-[#141413]">
            把已验证的电商带货视频生产流程工程化、模板化、批量化
          </h2>
          <p className="max-w-2xl text-sm text-[#62625d]">
            通过多因子选品打分、四段式爆款结构拆解、声明式分镜 DSL 与纯 FFmpeg 滤镜编译，一键并发产出标准 9:16 带货短视频。
          </p>
        </div>
        <div className="flex shrink-0 flex-wrap gap-2.5">
          <button
            type="button"
            onClick={() => onNavigateTab('products')}
            className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-4 py-2.5 text-sm font-medium text-[#141413] transition hover:bg-[#efefeb]"
          >
            浏览选品池
          </button>
          <button
            type="button"
            onClick={onOpenQuickLaunch}
            className="inline-flex items-center gap-2 rounded-xl bg-[#ea580c] px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#c2410c]"
          >
            <Rocket className="h-4 w-4" />
            一键启动带货流水线
          </button>
        </div>
      </section>

      {/* 核心指标 KPI 卡片 */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>精选潜力商品 / 总池</span>
            <Layers className="h-4 w-4 text-[#ea580c]" />
          </div>
          <div className="numTabular mt-3 flex items-baseline gap-1.5">
            <span className="text-3xl font-bold text-[#141413]">
              {loading ? '-' : (overview?.highPotentialProducts ?? 0)}
            </span>
            <span className="text-sm text-[#62625d]">/ {overview?.totalProducts ?? 0} 款</span>
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">综合推荐分 ≥ 85 分可测爆品</p>
        </div>

        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>已裂变结构化脚本</span>
            <Clapperboard className="h-4 w-4 text-[#ea580c]" />
          </div>
          <div className="numTabular mt-3 text-3xl font-bold text-[#141413]">
            {loading ? '-' : (overview?.totalScripts ?? 0)}
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">含自动广告法违禁词合规检测</p>
        </div>

        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>已交付 FFmpeg 成片</span>
            <Film className="h-4 w-4 text-[#15803d]" />
          </div>
          <div className="numTabular mt-3 flex items-baseline gap-2">
            <span className="text-3xl font-bold text-[#141413]">
              {loading ? '-' : (overview?.completedVideos ?? 0)}
            </span>
            {(overview?.activeRenderTasks ?? 0) > 0 && (
              <span className="rounded-full bg-[#fff4ed] px-2 py-0.5 text-xs font-medium text-[#ea580c]">
                {overview?.activeRenderTasks} 条渲染中
              </span>
            )}
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">
            平均渲染耗时 <span className="numTabular font-semibold text-[#141413]">{overview?.avgRenderSeconds ?? 0}s</span> / 条
          </p>
        </div>

        <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
          <div className="flex items-center justify-between text-xs font-medium text-[#62625d]">
            <span>插件分发归档任务</span>
            <CheckCircle2 className="h-4 w-4 text-[#15803d]" />
          </div>
          <div className="numTabular mt-3 text-3xl font-bold text-[#141413]">
            {loading ? '-' : (overview?.scheduledDistributions ?? 0)}
          </div>
          <p className="mt-1.5 text-xs text-[#62625d]">标准 BaseChannelAdapter 协议</p>
        </div>
      </section>

      {/* 下半区：FFmpeg 能力诊断 + 最新成片快览 */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-5">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-[#ea580c]" />
              <h3 className="text-sm font-semibold text-[#141413]">纯 FFmpeg 渲染内核自检</h3>
            </div>
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                ffmpeg?.available
                  ? 'bg-[#dcfce7] text-[#15803d]'
                  : 'bg-[#fee2e2] text-[#b91c1c]'
              }`}
            >
              {ffmpeg?.available ? '运行就绪' : '未检测到 FFmpeg'}
            </span>
          </div>

          <div className="space-y-3 text-xs">
            <div className="rounded-xl bg-[#fafaf8] p-3 font-mono text-[#141413]">
              {ffmpeg?.version ?? '正在探测本机 FFmpeg 环境...'}
            </div>

            <div>
              <div className="mb-1.5 font-medium text-[#62625d]">关键滤镜管线支持</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(ffmpeg?.filters ?? {}).map(([filterName, ok]) => (
                  <span
                    key={filterName}
                    className={`rounded-lg border px-2.5 py-1 font-mono ${
                      ok
                        ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                        : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                    }`}
                  >
                    {ok ? '✓' : '×'} {filterName}
                  </span>
                ))}
              </div>
            </div>

            <div>
              <div className="mb-1.5 font-medium text-[#62625d]">可用硬件加速编码器</div>
              <div className="flex flex-wrap gap-1.5">
                {(ffmpeg?.hardwareEncoders?.length ?? 0) > 0 ? (
                  ffmpeg?.hardwareEncoders.map((enc) => (
                    <span
                      key={enc}
                      className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-2.5 py-1 font-mono text-[#141413]"
                    >
                      {enc}
                    </span>
                  ))
                ) : (
                  <span className="text-[#62625d]">使用通用 libx264 编码器</span>
                )}
              </div>
            </div>
          </div>
        </section>

        <section className="rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-7">
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#141413]">最近渲染任务与成片</h3>
            <button
              type="button"
              onClick={() => onNavigateTab('studio')}
              className="text-xs font-semibold text-[#ea580c] hover:underline"
            >
              进入视频批量工厂 →
            </button>
          </div>

          {(overview?.recentRenders?.length ?? 0) === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#e4e4df] bg-[#fafaf8] py-10 text-center">
              <Play className="mb-2 h-8 w-8 text-[#a1a1aa]" />
              <p className="text-sm font-medium text-[#141413]">暂无成片记录</p>
              <p className="mt-1 text-xs text-[#62625d]">
                点击上方「一键启动带货流水线」，约 5 秒即可产出首批真实 MP4 成片。
              </p>
            </div>
          ) : (
            <div className="space-y-2.5">
              {overview?.recentRenders.map((task) => (
                <div
                  key={task.id}
                  className="flex items-center justify-between gap-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3.5 py-2.5"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[#141413]">
                        {task.id}
                      </span>
                      <span className="rounded bg-white px-1.5 py-0.5 text-[11px] text-[#62625d] border border-[#e4e4df]">
                        {task.templateId}
                      </span>
                    </div>
                    <p className="mt-0.5 truncate text-xs text-[#62625d]">{task.currentStep}</p>
                  </div>

                  <div className="flex items-center gap-3">
                    <div className="w-24">
                      <div className="h-1.5 overflow-hidden rounded-full bg-[#e4e4df]">
                        <div
                          className={`h-full rounded-full transition-all ${
                            task.status === 'failed'
                              ? 'bg-[#b91c1c]'
                              : task.status === 'completed'
                                ? 'bg-[#15803d]'
                                : 'bg-[#ea580c]'
                          }`}
                          style={{ width: `${task.progress}%` }}
                        />
                      </div>
                    </div>
                    <span className="numTabular w-12 text-right text-xs font-semibold text-[#141413]">
                      {task.status === 'completed'
                        ? `${(task.durationMs / 1000).toFixed(1)}s`
                        : `${task.progress}%`}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
