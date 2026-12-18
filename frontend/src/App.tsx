/** MerchFlow V2.0 真实带货矩阵运营作战台主应用 */

import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Clapperboard, Cpu, PlaySquare } from 'lucide-react'
import { harnessApi } from './api/harnessApi'
import { merchFlowApi } from './api/merchFlowApi'
import { v2Api } from './api/v2Api'
import { AiHubDialog } from './components/aiHubDialog'
import { WorkspaceShell } from './components/workspaceShell'
import type { NavRouteId } from './components/workspaceShell'
import { AccountMatrixView } from './pages/accountMatrixView'
import { AttributionView } from './pages/attributionView'
import { CampaignStudioView } from './pages/campaignStudioView'
import { HarnessLabView } from './pages/harnessLabView'
import { OpsCockpitView } from './pages/opsCockpitView'
import { ReviewScheduleView } from './pages/reviewScheduleView'
import type { LlmTestResult, TtsPreviewResult } from './types/merchFlowTypes'
import type { VideoAsrBreakdownResult } from './types/v2Types'

export function App() {
  const queryClient = useQueryClient()
  const [activeRoute, setActiveRoute] = useState<NavRouteId>('cockpit')
  const [activeProductId, setActiveProductId] = useState('')
  const [aiHubOpen, setAiHubOpen] = useState(false)
  const [aiHubInitialTab, setAiHubInitialTab] = useState<'llm' | 'tts' | 'video'>('llm')
  const [llmTestResult, setLlmTestResult] = useState<LlmTestResult | null>(null)
  const [ttsPreviewResult, setTtsPreviewResult] = useState<TtsPreviewResult | null>(null)
  const [forkingId, setForkingId] = useState<string | null>(null)
  const [busyVerifyId, setBusyVerifyId] = useState<string | null>(null)
  const [busyRepairId, setBusyRepairId] = useState<string | null>(null)
  const [mcpCallResult, setMcpCallResult] = useState<Record<string, unknown> | null>(null)
  const [asrBreakdownResult, setAsrBreakdownResult] = useState<VideoAsrBreakdownResult | null>(null)
  const [toast, setToast] = useState<{ type: 'ok' | 'err'; text: string } | null>(null)

  const notify = (type: 'ok' | 'err', text: string) => {
    setToast({ type, text })
    window.setTimeout(() => {
      setToast((curr) => (curr?.text === text ? null : curr))
    }, 4500)
  }

  // 全局查询
  const cockpitQuery = useQuery({
    queryKey: ['v2Cockpit'],
    queryFn: v2Api.getCockpit,
    refetchInterval: 5000,
  })

  const metaQuery = useQuery({
    queryKey: ['v2Meta'],
    queryFn: v2Api.getMeta,
  })

  const llmProvidersQuery = useQuery({
    queryKey: ['llmProviders'],
    queryFn: merchFlowApi.getLlmProviders,
  })

  const ttsHubQuery = useQuery({
    queryKey: ['ttsHub'],
    queryFn: v2Api.listTtsHubProviders,
  })

  const videoHubQuery = useQuery({
    queryKey: ['videoHub'],
    queryFn: v2Api.listVideoProviders,
  })

  const accountsQuery = useQuery({
    queryKey: ['v2Accounts'],
    queryFn: v2Api.listAccounts,
  })

  const productsQuery = useQuery({
    queryKey: ['products'],
    queryFn: () => merchFlowApi.listProducts(),
  })

  const clipsQuery = useQuery({
    queryKey: ['v2Clips', activeProductId],
    queryFn: () => v2Api.listCampaignClips(activeProductId),
    enabled: Boolean(activeProductId),
  })

  const variantsQuery = useQuery({
    queryKey: ['v2Variants'],
    queryFn: () => v2Api.listVariants(),
    refetchInterval: 4000,
  })

  const scheduleQuery = useQuery({
    queryKey: ['v2Schedule'],
    queryFn: () => v2Api.listSchedule(),
  })

  const attributionQuery = useQuery({
    queryKey: ['v2Attribution'],
    queryFn: v2Api.listAttribution,
  })

  const winningGenesQuery = useQuery({
    queryKey: ['v2WinningGenes'],
    queryFn: () => v2Api.getWinningGenes(),
  })

  const asrStatusQuery = useQuery({
    queryKey: ['v2AsrStatus'],
    queryFn: v2Api.getAsrStatus,
  })

  const harnessOverviewQuery = useQuery({
    queryKey: ['harnessOverview'],
    queryFn: harnessApi.getOverview,
    refetchInterval: 6000,
  })

  const evalPresetsQuery = useQuery({
    queryKey: ['harnessEvalPresets'],
    queryFn: harnessApi.getEvalPresets,
  })

  const evalRunsQuery = useQuery({
    queryKey: ['harnessEvalRuns'],
    queryFn: harnessApi.listEvalRuns,
  })

  const mcpMetaQuery = useQuery({
    queryKey: ['harnessMcpMeta'],
    queryFn: harnessApi.getMcpMeta,
  })

  const products = productsQuery.data ?? []
  const accounts = accountsQuery.data ?? []
  const variants = variantsQuery.data ?? []

  useEffect(() => {
    if (!activeProductId && products.length > 0) {
      setActiveProductId(products[0].id)
    }
  }, [products, activeProductId])

  const invalidateAll = () => {
    void queryClient.invalidateQueries({ queryKey: ['v2Cockpit'] })
    void queryClient.invalidateQueries({ queryKey: ['llmProviders'] })
    void queryClient.invalidateQueries({ queryKey: ['ttsHub'] })
    void queryClient.invalidateQueries({ queryKey: ['videoHub'] })
    void queryClient.invalidateQueries({ queryKey: ['v2Accounts'] })
    void queryClient.invalidateQueries({ queryKey: ['products'] })
    void queryClient.invalidateQueries({ queryKey: ['v2Clips'] })
    void queryClient.invalidateQueries({ queryKey: ['v2Variants'] })
    void queryClient.invalidateQueries({ queryKey: ['v2Schedule'] })
    void queryClient.invalidateQueries({ queryKey: ['v2Attribution'] })
    void queryClient.invalidateQueries({ queryKey: ['v2WinningGenes'] })
    void queryClient.invalidateQueries({ queryKey: ['v2AsrStatus'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessOverview'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessEvalPresets'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessEvalRuns'] })
  }

  // AI Hub Mutations
  const saveLlmMut = useMutation({
    mutationFn: merchFlowApi.saveLlmConfig,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `文本大模型已切换为：${res.activeDisplayName} (${res.activeModel})`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const activateLlmMut = useMutation({
    mutationFn: merchFlowApi.activateLlmProvider,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `已切换为：${res.activeDisplayName}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const clearLlmMut = useMutation({
    mutationFn: merchFlowApi.clearLlmProvider,
    onSuccess: () => {
      invalidateAll()
      setLlmTestResult(null)
      notify('ok', '已清除该文本厂商 API Key')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const testLlmMut = useMutation({
    mutationFn: merchFlowApi.testLlmConnection,
    onSuccess: (res) => setLlmTestResult(res),
    onError: (e: Error) =>
      setLlmTestResult({ ok: false, providerId: '', model: '', latencyMs: 0, message: e.message }),
  })

  const saveTtsMut = useMutation({
    mutationFn: v2Api.saveTtsHubProvider,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `默认语音厂商已更新为：${res.activeDisplayName} · ${res.activeVoice}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const clearTtsMut = useMutation({
    mutationFn: v2Api.clearTtsHubProvider,
    onSuccess: () => {
      invalidateAll()
      setTtsPreviewResult(null)
      notify('ok', '已清除该语音厂商 API Key')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const uploadCloneMut = useMutation({
    mutationFn: merchFlowApi.uploadVoiceCloneSample,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `克隆人声样本「${res.voiceCloneSampleName}」已上传`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const previewTtsMut = useMutation({
    mutationFn: v2Api.previewTtsHubProvider,
    onSuccess: (res) => setTtsPreviewResult(res),
    onError: (e: Error) =>
      setTtsPreviewResult({
        ok: false,
        providerUsed: '',
        modelUsed: '',
        voiceLabel: '',
        audioUrl: null,
        durationSec: 0,
        latencyMs: 0,
        finalTextPreview: null,
        message: e.message,
      }),
  })

  const saveVideoMut = useMutation({
    mutationFn: v2Api.saveVideoProvider,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `视频大模型已启用：${res.activeDisplayName} (${res.activeModel})`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const activateVideoMut = useMutation({
    mutationFn: v2Api.activateVideoProvider,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `视频大模型已切换为：${res.activeDisplayName}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const clearVideoMut = useMutation({
    mutationFn: v2Api.clearVideoProvider,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '已清除该视频大模型厂商 API Key')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const genAiClipMut = useMutation({
    mutationFn: v2Api.generateAiVideoClip,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', res.message)
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // 账号矩阵 Mutations
  const createAccMut = useMutation({
    mutationFn: v2Api.createAccount,
    onSuccess: (a) => {
      invalidateAll()
      notify('ok', `已创建矩阵账号「${a.name}」`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const updateAccMut = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Parameters<typeof v2Api.updateAccount>[1] }) =>
      v2Api.updateAccount(id, payload),
    onSuccess: (a) => {
      invalidateAll()
      notify('ok', `账号「${a.name}」配置已更新`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const toggleAccMut = useMutation({
    mutationFn: v2Api.toggleAccount,
    onSuccess: () => invalidateAll(),
    onError: (e: Error) => notify('err', e.message),
  })
  const deleteAccMut = useMutation({
    mutationFn: v2Api.deleteAccount,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '账号已删除')
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // 商品与 5 桶镜头库 Mutations
  const importProdCsvMut = useMutation({
    mutationFn: merchFlowApi.importProductsCsv,
    onSuccess: (r) => {
      invalidateAll()
      notify('ok', `成功导入 ${r.importedCount} 款单品项目`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const createProdMut = useMutation({
    mutationFn: merchFlowApi.createProduct,
    onSuccess: (p) => {
      invalidateAll()
      setActiveProductId(p.id)
      notify('ok', `已新建单品项目「${p.title}」`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const uploadClipMut = useMutation({
    mutationFn: ({
      productId,
      bucketType,
      file,
    }: {
      productId: string
      bucketType: Parameters<typeof v2Api.uploadClipToBucket>[1]
      file: File
    }) => v2Api.uploadClipToBucket(productId, bucketType, file),
    onSuccess: (c) => {
      invalidateAll()
      notify('ok', `素材「${c.fileName}」已入桶 (${c.bucketType})`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const splitVideoMut = useMutation({
    mutationFn: ({ productId, file }: { productId: string; file: File }) =>
      v2Api.autoSplitLongVideo(productId, file),
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `FFmpeg 自动切镜完成：已拆条并归入 5 桶共 ${res.createdCount} 段镜头`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const breakdownVideoMut = useMutation({
    mutationFn: ({
      productId,
      file,
      fallbackTranscript,
      alsoSplitToBuckets,
    }: {
      productId: string
      file: File
      fallbackTranscript: string
      alsoSplitToBuckets: boolean
    }) => v2Api.breakdownReferenceVideo(productId, file, fallbackTranscript, alsoSplitToBuckets),
    onSuccess: (res) => {
      setAsrBreakdownResult(res)
      invalidateAll()
      notify('ok', res.note || `爆款视频拆解完成（拆入 ${res.splitClipCount} 段镜头）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const moveClipMut = useMutation({
    mutationFn: ({
      clipId,
      bucketType,
    }: {
      clipId: string
      bucketType: Parameters<typeof v2Api.moveClipBucket>[1]
    }) => v2Api.moveClipBucket(clipId, bucketType),
    onSuccess: () => invalidateAll(),
    onError: (e: Error) => notify('err', e.message),
  })
  const deleteClipMut = useMutation({
    mutationFn: v2Api.deleteClip,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '镜头已移除')
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // 矩阵混剪、追裂、审片、排期与复盘 Mutations
  const batchGenMut = useMutation({
    mutationFn: v2Api.batchGenerateMatrix,
    onSuccess: (list) => {
      invalidateAll()
      notify('ok', `已启动 ${list.length} 条矩阵去重渲染任务，完成后自动进入「04 高速审片室」`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const forkWinnerMut = useMutation({
    mutationFn: (videoId: string) => {
      setForkingId(videoId)
      return v2Api.forkWinner(videoId, { count: 3, lockHookClip: true, fastPreview: true })
    },
    onSuccess: (list) => {
      setForkingId(null)
      invalidateAll()
      setActiveRoute('review')
      notify('ok', `爆款追裂已启动：已锁定原爆款 Hook 并生成 ${list.length} 条衍生去重视频`)
    },
    onError: (e: Error) => {
      setForkingId(null)
      notify('err', e.message)
    },
  })
  const reviewMut = useMutation({
    mutationFn: ({
      id,
      reviewStatus,
      reviewNote,
    }: {
      id: string
      reviewStatus: 'pending' | 'approved' | 'rejected' | 'discarded'
      reviewNote: string
    }) => v2Api.reviewVariant(id, { reviewStatus, reviewNote }),
    onSuccess: (v) => {
      invalidateAll()
      const map: Record<string, string> = {
        approved: '已过审并进入排期池',
        rejected: '已打回记录修改意见',
        discarded: '已淘汰丢弃',
      }
      notify('ok', `[${v.trackingCode}] ${map[v.reviewStatus] ?? '状态已更新'}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const autoFillMut = useMutation({
    mutationFn: () => v2Api.autoFillSchedule({ days: 7 }),
    onSuccess: (slots) => {
      invalidateAll()
      notify(
        'ok',
        slots.length > 0
          ? `智能错峰填槽完成：已为 ${slots.length} 条过审成片排入黄金时段`
          : '暂无新的待排期过审视频（请先在审片室过审成片）',
      )
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const deleteSlotMut = useMutation({
    mutationFn: v2Api.deleteScheduleSlot,
    onSuccess: () => invalidateAll(),
    onError: (e: Error) => notify('err', e.message),
  })
  const exportScheduleMut = useMutation({
    mutationFn: (publishDate?: string) => v2Api.exportScheduleBundles(publishDate),
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `已按账号/时段目录导出 ${res.exportedCount} 个完整发布包至 ${res.exportRootDir}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const addAttrMut = useMutation({
    mutationFn: v2Api.addAttribution,
    onSuccess: (r) => {
      invalidateAll()
      notify('ok', `已录入单视频效果数据（ROI ${r.roi}）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const importAttrCsvMut = useMutation({
    mutationFn: v2Api.importAttributionCsv,
    onSuccess: (res) => {
      invalidateAll()
      notify(
        'ok',
        `报表自动对账完成：共 ${res.totalRows} 行，精准匹配回 ${res.matchedCount} 条 Video ID`,
      )
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // V3 Agent Harness Mutations
  const verifyVariantMut = useMutation({
    mutationFn: (variantId: string) => {
      setBusyVerifyId(variantId)
      return harnessApi.verifyVariant(variantId)
    },
    onSuccess: (rep) => {
      setBusyVerifyId(null)
      invalidateAll()
      notify(
        rep.passed ? 'ok' : 'err',
        `7 维确定性+视觉质检完成：得分 ${rep.totalScore}/100（${rep.passed ? '全部达标' : '发现阻断项，建议点击自动自愈'}）`,
      )
    },
    onError: (e: Error) => {
      setBusyVerifyId(null)
      notify('err', e.message)
    },
  })

  const repairVariantMut = useMutation({
    mutationFn: ({
      variantId,
      forceRerenderFirst,
      humanFeedback,
    }: {
      variantId: string
      forceRerenderFirst?: boolean
      humanFeedback?: string
    }) => {
      setBusyRepairId(variantId)
      return harnessApi.repairVariant(variantId, {
        maxRepairRounds: 2,
        forceRerenderFirst,
        humanFeedback,
      })
    },
    onSuccess: (run) => {
      setBusyRepairId(null)
      invalidateAll()
      notify('ok', `Harness 闭环完成：${run.summary}`)
    },
    onError: (e: Error) => {
      setBusyRepairId(null)
      notify('err', e.message)
    },
  })

  const runEvalMut = useMutation({
    mutationFn: harnessApi.runEval,
    onSuccess: (ev) => {
      invalidateAll()
      notify('ok', `Eval 评测完成：冠军组合「${ev.winnerLabel}」（总耗时 ${(ev.totalDurationMs / 1000).toFixed(1)}s）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })

  const runEvalSuiteMut = useMutation({
    mutationFn: harnessApi.runEvalSuite,
    onSuccess: (ev) => {
      invalidateAll()
      notify('ok', `多商品批量 Eval Suite 完成：跨商品冠军「${ev.winnerLabel}」（耗时 ${(ev.totalDurationMs / 1000).toFixed(1)}s）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })

  const mcpCallMut = useMutation({
    mutationFn: ({ toolName, args }: { toolName: string; args: Record<string, unknown> }) =>
      harnessApi.callMcpJsonRpc({
        jsonrpc: '2.0',
        id: Date.now(),
        method: 'tools/call',
        params: { name: toolName, arguments: args },
      }),
    onSuccess: (res) => {
      setMcpCallResult(res)
      invalidateAll()
      notify('ok', 'MCP JSON-RPC 2.0 工具调用成功')
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // 顶栏上下文主快捷操作（按当前页面动态呈现，减少跳转路径）
  const renderTopActions = () => (
    <>
      {activeRoute === 'cockpit' && (
        <button
          type="button"
          onClick={() => setActiveRoute('campaigns')}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c]"
        >
          <Clapperboard className="h-3.5 w-3.5" />
          进入混剪车间
        </button>
      )}
      {activeRoute === 'campaigns' && (
        <button
          type="button"
          onClick={() => setActiveRoute('review')}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
        >
          <PlaySquare className="h-3.5 w-3.5 text-[#fb923c]" />
          去审片 ({cockpitQuery.data?.pendingReviewCount ?? 0})
        </button>
      )}
      {activeRoute === 'review' && (
        <button
          type="button"
          onClick={() => setActiveRoute('calendar')}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-white px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#f5f5f2]"
        >
          前往排期日历
          <ArrowRight className="h-3.5 w-3.5 text-[#ea580c]" />
        </button>
      )}
      <button
        type="button"
        onClick={() => {
          setAiHubInitialTab('tts')
          setAiHubOpen(true)
        }}
        className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
      >
        <Cpu className="h-3.5 w-3.5 text-[#ea580c]" />
        <span className="hidden sm:inline">AI 模型中心</span>
      </button>
    </>
  )

  return (
    <>
      <WorkspaceShell
        activeRoute={activeRoute}
        onSelectRoute={(r) => setActiveRoute(r)}
        counts={{
          pendingReview: cockpitQuery.data?.pendingReviewCount ?? 0,
          scheduledCount: (scheduleQuery.data ?? []).length,
          accountsCount: accounts.length,
          productsCount: products.length,
          activeRendering: cockpitQuery.data?.activeRenderingCount ?? 0,
          needsAttention: harnessOverviewQuery.data?.needsAttentionCount ?? 0,
          evalRunsCount: (evalRunsQuery.data ?? []).length,
        }}
        modelStatus={{
          llmActive: Boolean(llmProvidersQuery.data?.usingExternalLlm),
          llmLabel: llmProvidersQuery.data?.usingExternalLlm
            ? llmProvidersQuery.data.activeDisplayName.split('（')[0]
            : '本地规则',
          ttsLabel: ttsHubQuery.data?.activeDisplayName.split('（')[0] ?? 'Edge-TTS',
          videoActive: Boolean(videoHubQuery.data?.usingVideoModel),
          videoLabel: videoHubQuery.data?.usingVideoModel
            ? videoHubQuery.data.activeDisplayName.split('（')[0]
            : '未配置',
        }}
        onOpenAiHub={(tab) => {
          setAiHubInitialTab(tab)
          setAiHubOpen(true)
        }}
        topActions={renderTopActions()}
      >
        {activeRoute === 'cockpit' && (
          <OpsCockpitView
            cockpit={cockpitQuery.data}
            loading={cockpitQuery.isLoading}
            forkingId={forkingId}
            onNavigate={(t) => setActiveRoute(t)}
            onForkWinner={(vid) => forkWinnerMut.mutate(vid)}
          />
        )}

        {activeRoute === 'accounts' && (
          <AccountMatrixView
            accounts={accounts}
            ttsOverview={ttsHubQuery.data}
            templates={metaQuery.data?.templates ?? []}
            saving={createAccMut.isPending || updateAccMut.isPending}
            onCreateAccount={(payload) => createAccMut.mutate(payload)}
            onUpdateAccount={(id, payload) => updateAccMut.mutate({ id, payload })}
            onToggleAccount={(id) => toggleAccMut.mutate(id)}
            onDeleteAccount={(id) => deleteAccMut.mutate(id)}
            onOpenTtsHub={() => {
              setAiHubInitialTab('tts')
              setAiHubOpen(true)
            }}
          />
        )}

        {activeRoute === 'campaigns' && (
          <CampaignStudioView
            products={products}
            activeProductId={activeProductId}
            accounts={accounts}
            clips={clipsQuery.data ?? []}
            variants={variants}
            templates={metaQuery.data?.templates ?? []}
            buckets={metaQuery.data?.buckets ?? []}
            videoOverview={videoHubQuery.data}
            asrStatus={asrStatusQuery.data}
            asrBreakdownResult={asrBreakdownResult}
            uploadingClip={uploadClipMut.isPending}
            splittingVideo={splitVideoMut.isPending}
            breakingDownVideo={breakdownVideoMut.isPending}
            generatingAiClip={genAiClipMut.isPending}
            generatingMatrix={batchGenMut.isPending}
            onOpenVideoModelHub={() => {
              setAiHubInitialTab('video')
              setAiHubOpen(true)
            }}
            onGenerateAiVideoClip={(p) => genAiClipMut.mutate(p)}
            onBreakdownReferenceVideo={(productId, file, fallbackTranscript, alsoSplitToBuckets) =>
              breakdownVideoMut.mutate({ productId, file, fallbackTranscript, alsoSplitToBuckets })
            }
            onSelectProduct={(pid) => setActiveProductId(pid)}
            onImportProductCsv={(f) => importProdCsvMut.mutate(f)}
            onCreateProduct={(p) => createProdMut.mutate(p)}
            onUploadClip={(productId, bucketType, file) =>
              uploadClipMut.mutate({ productId, bucketType, file })
            }
            onAutoSplitLongVideo={(productId, file) => splitVideoMut.mutate({ productId, file })}
            onMoveClipBucket={(clipId, bucketType) => moveClipMut.mutate({ clipId, bucketType })}
            onDeleteClip={(clipId) => deleteClipMut.mutate(clipId)}
            onBatchGenerateMatrix={(payload) => batchGenMut.mutate(payload)}
            onGoReview={() => setActiveRoute('review')}
          />
        )}

        {(activeRoute === 'review' || activeRoute === 'calendar') && (
          <ReviewScheduleView
            mode={activeRoute}
            variants={variants}
            accounts={accounts}
            scheduleSlots={scheduleQuery.data ?? []}
            busyAutoFill={autoFillMut.isPending}
            busyExport={exportScheduleMut.isPending}
            busyRepairId={busyRepairId}
            onReviewVariant={(id, reviewStatus, reviewNote) =>
              reviewMut.mutate({ id, reviewStatus, reviewNote })
            }
            onRepairVariant={(id, humanFeedback) =>
              repairVariantMut.mutate({ variantId: id, forceRerenderFirst: false, humanFeedback })
            }
            onAutoFillSchedule={() => autoFillMut.mutate()}
            onDeleteSlot={(id) => deleteSlotMut.mutate(id)}
            onExportTodayBundles={(d) => exportScheduleMut.mutate(d)}
          />
        )}

        {activeRoute === 'attribution' && (
          <AttributionView
            variants={variants}
            accounts={accounts}
            performances={attributionQuery.data ?? []}
            winningGenes={winningGenesQuery.data}
            forkingId={forkingId}
            importingCsv={importAttrCsvMut.isPending}
            onImportCsv={(f) => importAttrCsvMut.mutate(f)}
            onRecordPerformance={(p) => addAttrMut.mutate(p)}
            onForkWinner={(vid) => forkWinnerMut.mutate(vid)}
          />
        )}

        {(activeRoute === 'harnessLoop' ||
          activeRoute === 'harnessEval' ||
          activeRoute === 'harnessMcp') && (
          <HarnessLabView
            section={
              activeRoute === 'harnessLoop'
                ? 'loop'
                : activeRoute === 'harnessEval'
                  ? 'eval'
                  : 'mcp'
            }
            overview={harnessOverviewQuery.data}
            variants={variants}
            products={products}
            evalPresets={evalPresetsQuery.data}
            evalRuns={evalRunsQuery.data ?? []}
            mcpMeta={mcpMetaQuery.data}
            busyVerifyId={busyVerifyId}
            busyRepairId={busyRepairId}
            runningEval={runEvalMut.isPending || runEvalSuiteMut.isPending}
            runningMcpCall={mcpCallMut.isPending}
            mcpCallResult={mcpCallResult}
            onVerifyVariant={(id) => verifyVariantMut.mutate(id)}
            onRepairVariant={(id, forceRerenderFirst, humanFeedback) =>
              repairVariantMut.mutate({ variantId: id, forceRerenderFirst, humanFeedback })
            }
            onRunEval={(payload) => runEvalMut.mutate(payload)}
            onRunEvalSuite={(payload) => runEvalSuiteMut.mutate(payload)}
            onExecuteMcpTool={(toolName, args) => mcpCallMut.mutate({ toolName, args })}
            onCopySuccess={(msg) => notify('ok', msg)}
          />
        )}
      </WorkspaceShell>

      {/* 状态轻提示 */}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className="fixed right-5 bottom-5 z-40 max-w-md rounded-xl border px-4 py-3 text-xs font-medium shadow-lg"
          style={{
            backgroundColor: toast.type === 'ok' ? '#141413' : '#fef2f2',
            borderColor: toast.type === 'ok' ? '#27272a' : '#fecaca',
            color: toast.type === 'ok' ? '#ffffff' : '#b91c1c',
          }}
        >
          {toast.text}
        </div>
      )}

      {/* 统一多厂商 AI 模型与语音/视频中心原生 <dialog> */}
      <AiHubDialog
        open={aiHubOpen}
        initialTab={aiHubInitialTab}
        llmOverview={llmProvidersQuery.data}
        ttsOverview={ttsHubQuery.data}
        videoOverview={videoHubQuery.data}
        savingLlm={saveLlmMut.isPending}
        testingLlm={testLlmMut.isPending}
        llmTestResult={llmTestResult}
        savingTts={saveTtsMut.isPending}
        previewingTts={previewTtsMut.isPending}
        uploadingCloneSample={uploadCloneMut.isPending}
        ttsPreviewResult={ttsPreviewResult}
        savingVideo={saveVideoMut.isPending}
        onClose={() => setAiHubOpen(false)}
        onSaveLlm={(p) => saveLlmMut.mutate(p)}
        onActivateLlm={(id) => activateLlmMut.mutate(id)}
        onClearLlm={(id) => clearLlmMut.mutate(id)}
        onTestLlm={(p) => testLlmMut.mutate(p)}
        onResetLlmTest={() => setLlmTestResult(null)}
        onSaveTts={(p) => saveTtsMut.mutate(p)}
        onClearTts={(id) => clearTtsMut.mutate(id)}
        onUploadCloneSample={(f) => uploadCloneMut.mutate(f)}
        onPreviewTts={(p) => previewTtsMut.mutate(p)}
        onResetTtsPreview={() => setTtsPreviewResult(null)}
        onSaveVideo={(p) => saveVideoMut.mutate(p)}
        onActivateVideo={(id) => activateVideoMut.mutate(id)}
        onClearVideo={(id) => clearVideoMut.mutate(id)}
      />
    </>
  )
}

export default App
