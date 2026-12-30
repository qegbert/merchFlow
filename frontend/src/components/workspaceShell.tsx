/** MerchFlow 现代桌面端工作台外壳：左侧可折叠分组侧边栏 + 窄屏原生 <dialog> 侧滑抽屉 + 56px 紧凑顶栏 */

import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  CalendarDays,
  Clapperboard,
  Cpu,
  Flame,
  FlaskConical,
  LayoutDashboard,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  PlaySquare,
  Search,
  Settings2,
  ShieldCheck,
  Terminal,
  Users,
  X,
} from 'lucide-react'
import type { FeatureFlags } from '../types/toolConfigTypes'

export type NavRouteId =
  | 'cockpit'
  | 'discovery'
  | 'campaigns'
  | 'review'
  | 'calendar'
  | 'attribution'
  | 'accounts'
  | 'settings'
  | 'harnessLoop'
  | 'harnessEval'
  | 'harnessMcp'

export interface RouteMeta {
  id: NavRouteId
  label: string
  subtitle: string
  group: 'ops' | 'assets' | 'harness'
  icon: typeof LayoutDashboard
  badge?: number
  badgeTone?: 'default' | 'warn' | 'accent'
}

interface WorkspaceShellProps {
  activeRoute: NavRouteId
  onSelectRoute: (route: NavRouteId) => void
  counts: {
    pendingReview: number
    scheduledCount: number
    accountsCount: number
    productsCount: number
    activeRendering: number
    needsAttention: number
    evalRunsCount: number
    customToolsCount?: number
  }
  featureFlags?: FeatureFlags
  modelStatus: {
    llmActive: boolean
    llmLabel: string
    ttsLabel: string
    videoActive: boolean
    videoLabel: string
  }
  onOpenAiHub: (tab: 'llm' | 'tts' | 'video') => void
  topActions?: ReactNode
  demoBanner?: ReactNode
  children: ReactNode
}

const GROUP_TITLES: Record<'ops' | 'assets' | 'harness', string> = {
  ops: '日常带货主流程',
  assets: '矩阵资产与扩展',
  harness: '高级工程与评测',
}

export function WorkspaceShell({
  activeRoute,
  onSelectRoute,
  counts,
  featureFlags,
  modelStatus,
  onOpenAiHub,
  topActions,
  demoBanner,
  children,
}: WorkspaceShellProps) {
  const [collapsed, setCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem('mf_sidebar_collapsed') === '1'
    } catch {
      return false
    }
  })

  // 窄屏原生 <dialog> 导航抽屉（遵循 Modern Web Guidance: scroll-snap + IntersectionObserver）
  const drawerRef = useRef<HTMLDialogElement>(null)
  const scrollerRef = useRef<HTMLDivElement>(null)
  const sheetRef = useRef<HTMLElement>(null)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const toggleCollapsed = () => {
    setCollapsed((prev) => {
      const next = !prev
      try {
        window.localStorage.setItem('mf_sidebar_collapsed', next ? '1' : '0')
      } catch {
        // 忽略存储限制
      }
      return next
    })
  }

  useEffect(() => {
    const dialog = drawerRef.current
    const scroller = scrollerRef.current
    const sheet = sheetRef.current
    if (!dialog || !scroller || !sheet) return

    // 不支持 CSS scroll-driven animation 时以 scroll 监听渐进更新遮罩透明度
    const supportsAnimTimeline =
      typeof CSS !== 'undefined' && CSS.supports('animation-timeline', 'scroll()')
    const onScroll = () => {
      if (!supportsAnimTimeline && sheet.offsetWidth > 0) {
        const ratio = Math.max(0, Math.min(1, 1 - scroller.scrollLeft / sheet.offsetWidth))
        dialog.style.setProperty('--drawer-backdrop', String(ratio))
      }
    }
    scroller.addEventListener('scroll', onScroll, { passive: true })

    const visibleThreshold = Math.max(0.001, 1 / Math.max(window.innerWidth, 320))
    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[entries.length - 1]
        if (!entry) return
        if (entry.intersectionRatio < visibleThreshold && dialog.open) {
          dialog.close()
          setDrawerOpen(false)
        } else if (entry.intersectionRatio >= 0.98) {
          setDrawerOpen(true)
        }
      },
      { root: dialog, threshold: [visibleThreshold, 0.98] },
    )
    observer.observe(sheet)

    return () => {
      scroller.removeEventListener('scroll', onScroll)
      observer.disconnect()
    }
  }, [])

  const openMobileDrawer = async () => {
    const dialog = drawerRef.current
    const scroller = scrollerRef.current
    if (!dialog || !scroller) return
    if (!dialog.open) {
      dialog.showModal()
    }
    if (typeof CSS === 'undefined' || !CSS.supports('scroll-initial-target', 'nearest')) {
      scroller.scrollTo({ left: scroller.offsetWidth, behavior: 'instant' as ScrollBehavior })
      await new Promise<void>((resolve) =>
        requestAnimationFrame(() => requestAnimationFrame(() => resolve())),
      )
    }
    scroller.scrollTo({ left: 0, behavior: 'auto' })
  }

  const closeMobileDrawer = () => {
    const scroller = scrollerRef.current
    const dialog = drawerRef.current
    if (!dialog?.open) return
    if (scroller) {
      scroller.scrollTo({ left: scroller.offsetWidth, behavior: 'auto' })
    } else {
      dialog.close()
      setDrawerOpen(false)
    }
  }

  const routes: RouteMeta[] = [
    {
      id: 'cockpit',
      label: '今日概览',
      subtitle: '待办预警、各账号今日排期饱和度与高 ROI 爆款速览',
      group: 'ops',
      icon: LayoutDashboard,
    },
    {
      id: 'discovery',
      label: 'AI 爆品调研',
      subtitle: '博查/Tavily 联网搜索爆品频次与消费者痛点统计，一键导入单品池',
      group: 'assets',
      icon: Search,
    },
    {
      id: 'campaigns',
      label: '素材与混剪车间',
      subtitle: '单品项目、参考爆款 ASR 拆解、5 桶镜头库与矩阵批量出片',
      group: 'ops',
      icon: Clapperboard,
      badge: counts.productsCount,
    },
    {
      id: 'review',
      label: '高速审片室',
      subtitle: '大屏 9:16 键盘秒审（↑/↓/A/R/D）与按人工批注定向自愈',
      group: 'ops',
      icon: PlaySquare,
      badge: counts.pendingReview,
      badgeTone: counts.pendingReview > 0 ? 'accent' : 'default',
    },
    {
      id: 'calendar',
      label: '错峰排期日历',
      subtitle: '账号 × 7 天黄金时段防撞车排布与分目录一键打包导出',
      group: 'ops',
      icon: CalendarDays,
      badge: counts.scheduledCount,
    },
    {
      id: 'attribution',
      label: '复盘与爆款追裂',
      subtitle: '原样 CSV 自动对账回单视频、高转化基因胜率与一键追裂',
      group: 'ops',
      icon: Flame,
    },
    {
      id: 'accounts',
      label: '账号矩阵',
      subtitle: '差异化人设、绑定语音引擎与音色、版式与每日黄金时段',
      group: 'assets',
      icon: Users,
      badge: counts.accountsCount,
    },
    {
      id: 'settings',
      label: '配置与工具中心',
      subtitle: '环境一键诊断、6 大内置工具、自由注册自定义 Webhook/API 工具与模块开关',
      group: 'assets',
      icon: Settings2,
      badge: counts.customToolsCount,
    },
    {
      id: 'harnessLoop',
      label: '质检与自愈',
      subtitle: '7 维 FFmpeg + 多模态视觉质检台账与自动修复重渲轨迹',
      group: 'harness',
      icon: ShieldCheck,
      badge: counts.needsAttention,
      badgeTone: counts.needsAttention > 0 ? 'warn' : 'default',
    },
    {
      id: 'harnessEval',
      label: '多模型评测',
      subtitle: '单品对比 & 多商品批量 Eval Suite（Pass@1 / P50 / P95 / 成本）',
      group: 'harness',
      icon: FlaskConical,
      badge: counts.evalRunsCount,
    },
    {
      id: 'harnessMcp',
      label: 'CLI 与 MCP',
      subtitle: '18 个标准 Agent 工具（含用户自定义工具）在线演练与外部 Agent 接入',
      group: 'harness',
      icon: Terminal,
    },
  ]

  const visibleRoutes = routes.filter((r) => {
    if (r.id === 'discovery' && featureFlags?.enableDiscovery === false) return false
    if (r.group === 'harness' && featureFlags?.enableHarnessLab === false) return false
    return true
  })

  const currentMeta = routes.find((r) => r.id === activeRoute) ?? routes[0]
  const groupedOrder: Array<'ops' | 'assets' | 'harness'> = ['ops', 'assets', 'harness']

  const renderNavContent = (isCompact: boolean, onItemClick?: () => void) => (
    <>
      {/* 品牌区 */}
      <div
        className={`flex h-14 shrink-0 items-center border-b border-[#e4e4de] ${
          isCompact ? 'justify-center px-2' : 'justify-between px-4'
        }`}
      >
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#141413] font-mono text-xs font-bold text-[#fb923c]">
            MF
          </div>
          {!isCompact && (
            <div className="min-w-0">
              <div className="flex items-center gap-1.5">
                <span className="truncate text-sm font-bold tracking-tight text-[#141413]">
                  MerchFlow
                </span>
                <span className="rounded bg-[#fff4ed] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#c2410c]">
                  V3.1
                </span>
              </div>
              <div className="truncate text-[10px] text-[#62625d]">电商矩阵 · Agent Harness</div>
            </div>
          )}
        </div>
        {!isCompact && !onItemClick && (
          <button
            type="button"
            onClick={toggleCollapsed}
            title="收起侧边栏"
            aria-label="收起侧边栏"
            className="rounded-lg p-1.5 text-[#62625d] transition hover:bg-[#e4e4de]/70 hover:text-[#141413]"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* 分组导航列表 */}
      <nav aria-label="主工作台导航" className="merchScroll flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
        {groupedOrder.map((groupKey) => {
          const items = visibleRoutes.filter((r) => r.group === groupKey)
          if (items.length === 0) return null
          return (
            <div key={groupKey}>
              {!isCompact && (
                <div className="mb-1.5 px-2.5 text-[10px] font-semibold tracking-wider text-[#85857e]">
                  {GROUP_TITLES[groupKey]}
                </div>
              )}
              <div className="space-y-0.5">
                {items.map((item) => {
                  const Icon = item.icon
                  const isActive = activeRoute === item.id
                  return (
                    <button
                      key={item.id}
                      type="button"
                      title={isCompact ? item.label : undefined}
                      aria-current={isActive ? 'page' : undefined}
                      onClick={() => {
                        onSelectRoute(item.id)
                        onItemClick?.()
                      }}
                      className={`group flex w-full items-center rounded-xl text-xs font-medium transition ${
                        isCompact ? 'justify-center px-0 py-2.5' : 'justify-between gap-2 px-2.5 py-2'
                      } ${
                        isActive
                          ? 'bg-[#141413] font-semibold text-white shadow-xs'
                          : 'text-[#3f3f3c] hover:bg-[#e4e4de]/65 hover:text-[#141413]'
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-2.5">
                        <Icon
                          className={`h-4 w-4 shrink-0 ${
                            isActive
                              ? 'text-[#fb923c]'
                              : 'text-[#62625d] group-hover:text-[#141413]'
                          }`}
                        />
                        {!isCompact && <span className="truncate">{item.label}</span>}
                      </span>

                      {!isCompact && item.badge !== undefined && item.badge > 0 && (
                        <span
                          className={`numTabular shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-semibold ${
                            isActive
                              ? 'bg-white/15 text-white'
                              : item.badgeTone === 'accent'
                                ? 'bg-[#ea580c] text-white'
                                : item.badgeTone === 'warn'
                                  ? 'bg-[#fee2e2] text-[#b91c1c]'
                                  : 'bg-[#e4e4de] text-[#3f3f3c]'
                          }`}
                        >
                          {item.badge}
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
            </div>
          )
        })}
      </nav>

      {/* 底部统一 AI 模型状态入口卡片 */}
      <div className="shrink-0 border-t border-[#e4e4de] p-2.5">
        {isCompact ? (
          <div className="flex flex-col items-center gap-1.5">
            <button
              type="button"
              onClick={() => onOpenAiHub('tts')}
              title="AI 模型与语音/视频中心"
              aria-label="打开 AI 模型中心"
              className="flex h-9 w-9 items-center justify-center rounded-xl border border-[#dcdcd5] bg-white text-[#ea580c] hover:bg-[#fff4ed]"
            >
              <Cpu className="h-4 w-4" />
            </button>
            {!onItemClick && (
              <button
                type="button"
                onClick={toggleCollapsed}
                title="展开侧边栏"
                aria-label="展开侧边栏"
                className="rounded-lg p-1.5 text-[#62625d] hover:bg-[#e4e4de]/70 hover:text-[#141413]"
              >
                <PanelLeftOpen className="h-4 w-4" />
              </button>
            )}
          </div>
        ) : (
          <div className="rounded-xl border border-[#e0e0d9] bg-white p-2.5">
            <div className="flex items-center justify-between">
              <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[#141413]">
                <Cpu className="h-3.5 w-3.5 text-[#ea580c]" />
                AI 模型引擎
              </span>
              <button
                type="button"
                onClick={() => {
                  onOpenAiHub('llm')
                  onItemClick?.()
                }}
                className="text-[11px] font-semibold text-[#ea580c] hover:underline"
              >
                配置
              </button>
            </div>
            <div className="mt-2 space-y-1 text-[11px]">
              <button
                type="button"
                onClick={() => {
                  onOpenAiHub('llm')
                  onItemClick?.()
                }}
                className="flex w-full items-center justify-between rounded-md px-1.5 py-0.5 text-left hover:bg-[#f5f5f2]"
              >
                <span className="flex items-center gap-1.5 text-[#62625d]">
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      modelStatus.llmActive ? 'bg-[#15803d]' : 'bg-[#a1a1aa]'
                    }`}
                  />
                  文本
                </span>
                <span className="max-w-[116px] truncate font-medium text-[#141413]">
                  {modelStatus.llmLabel}
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  onOpenAiHub('tts')
                  onItemClick?.()
                }}
                className="flex w-full items-center justify-between rounded-md px-1.5 py-0.5 text-left hover:bg-[#f5f5f2]"
              >
                <span className="flex items-center gap-1.5 text-[#62625d]">
                  <span className="h-1.5 w-1.5 rounded-full bg-[#15803d]" />
                  语音
                </span>
                <span className="max-w-[116px] truncate font-medium text-[#15803d]">
                  {modelStatus.ttsLabel}
                </span>
              </button>

              <button
                type="button"
                onClick={() => {
                  onOpenAiHub('video')
                  onItemClick?.()
                }}
                className="flex w-full items-center justify-between rounded-md px-1.5 py-0.5 text-left hover:bg-[#f5f5f2]"
              >
                <span className="flex items-center gap-1.5 text-[#62625d]">
                  <span
                    className={`h-1.5 w-1.5 rounded-full ${
                      modelStatus.videoActive ? 'bg-[#ea580c]' : 'bg-[#d4d4d8]'
                    }`}
                  />
                  视频
                </span>
                <span
                  className={`max-w-[116px] truncate font-medium ${
                    modelStatus.videoActive ? 'text-[#ea580c]' : 'text-[#85857e]'
                  }`}
                >
                  {modelStatus.videoLabel}
                </span>
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  )

  return (
    <div className="flex h-dvh w-full overflow-hidden bg-[#f5f5f2] text-[#141413]">
      {/* 桌面端固定左侧可折叠侧边栏 */}
      <aside
        className={`hidden shrink-0 flex-col border-r border-[#e4e4de] bg-[#efefea] transition-[width] duration-200 lg:flex ${
          collapsed ? 'w-[68px]' : 'w-[236px]'
        }`}
      >
        {renderNavContent(collapsed)}
      </aside>

      {/* 窄屏原生 <dialog> 导航抽屉 */}
      <dialog
        ref={drawerRef}
        className="navDrawer"
        aria-label="主导航菜单"
        onClick={(e) => {
          if (sheetRef.current && !sheetRef.current.contains(e.target as Node)) {
            closeMobileDrawer()
          }
        }}
        onCancel={(e) => {
          if (e.cancelable) {
            e.preventDefault()
            closeMobileDrawer()
          }
        }}
      >
        <div ref={scrollerRef} className="navDrawerScroller">
          <aside ref={sheetRef} className="navDrawerSheet">
            <div className="flex items-center justify-end border-b border-[#e4e4de] px-3 py-2 lg:hidden">
              <button
                type="button"
                autoFocus
                onClick={closeMobileDrawer}
                aria-label="关闭菜单"
                className="rounded-lg p-1.5 text-[#62625d] hover:bg-[#e4e4de]"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            {renderNavContent(false, closeMobileDrawer)}
          </aside>
        </div>
      </dialog>

      {/* 右侧主区域：56px 单行紧凑顶栏 + 全宽独立滚动内容区 */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[#e4e4de] bg-white/95 px-4 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              aria-label="打开导航菜单"
              aria-expanded={drawerOpen}
              onClick={() => void openMobileDrawer()}
              className="rounded-lg border border-[#e4e4de] p-1.5 text-[#141413] hover:bg-[#f5f5f2] lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>

            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h1 className="truncate text-sm font-bold text-[#141413] sm:text-base">
                  {currentMeta.label}
                </h1>
                {featureFlags?.enableOfflineOnlyMode && (
                  <span className="inline-flex shrink-0 items-center rounded-full bg-[#141413] px-2 py-0.5 text-[10px] font-semibold text-[#fb923c]">
                    纯离线隐私模式
                  </span>
                )}
                {counts.activeRendering > 0 && (
                  <span className="inline-flex shrink-0 items-center gap-1.5 rounded-full bg-[#fff4ed] px-2 py-0.5 text-[11px] font-semibold text-[#c2410c]">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#ea580c]" />
                    {counts.activeRendering} 条渲染中
                  </span>
                )}
              </div>
              <p className="hidden truncate text-[11px] text-[#62625d] md:block">
                {currentMeta.subtitle}
              </p>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">{topActions}</div>
        </header>

        {demoBanner}

        <main className="merchScroll flex-1 overflow-y-auto px-4 py-5 sm:px-6">
          <div className="mx-auto w-full max-w-[1600px]">{children}</div>
        </main>
      </div>
    </div>
  )
}
