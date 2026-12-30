/** MerchFlow V2.0 真实带货矩阵运营作战台主应用 */

import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, Clapperboard, Cpu, PlaySquare, Settings2 } from 'lucide-react'
import { harnessApi } from './api/harnessApi'
import { merchFlowApi } from './api/merchFlowApi'
import { toolConfigApi } from './api/toolConfigApi'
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
import { SettingsToolsView } from './pages/settingsToolsView'
import { TrendDiscoveryView } from './pages/trendDiscoveryView'
import type { LlmTestResult, TtsPreviewResult } from './types/merchFlowTypes'
import type { CustomToolInvokeResult } from './types/toolConfigTypes'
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
  const [busyTweakId, setBusyTweakId] = useState<string | null>(null)
  const [adoptingTitle, setAdoptingTitle] = useState<string | null>(null)
  const [mcpCallResult, setMcpCallResult] = useState<Record<string, unknown> | null>(null)
  const [asrBreakdownResult, setAsrBreakdownResult] = useState<VideoAsrBreakdownResult | null>(null)
  const [includeDemoAttr, setIncludeDemoAttr] = useState(false)
  const [demoNotice, setDemoNotice] = useState<string | null>(null)
  const [invokingToolId, setInvokingToolId] = useState<string | null>(null)
  const [lastInvokeResult, setLastInvokeResult] = useState<CustomToolInvokeResult | null>(null)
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
    queryKey: ['v2Attribution', includeDemoAttr],
    queryFn: () => v2Api.listAttribution(includeDemoAttr),
  })

  const attributionSummaryQuery = useQuery({
    queryKey: ['v2AttributionSummary', includeDemoAttr],
    queryFn: () => v2Api.getAttributionSummary(includeDemoAttr),
  })

  const winningGenesQuery = useQuery({
    queryKey: ['v2WinningGenes'],
    queryFn: () => v2Api.getWinningGenes(),
  })

  const asrStatusQuery = useQuery({
    queryKey: ['v2AsrStatus'],
    queryFn: v2Api.getAsrStatus,
  })

  const bgmTracksQuery = useQuery({
    queryKey: ['v2BgmTracks'],
    queryFn: v2Api.listBgmTracks,
  })

  const swapProvidersQuery = useQuery({
    queryKey: ['v2CharacterSwap'],
    queryFn: v2Api.listCharacterSwapProviders,
  })

  const searchProvidersQuery = useQuery({
    queryKey: ['v2SearchProviders'],
    queryFn: v2Api.listSearchProviders,
  })

  const discoveryRunsQuery = useQuery({
    queryKey: ['v2DiscoveryRuns'],
    queryFn: v2Api.listDiscoveryRuns,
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

  // 统一配置与自由工具中心查询
  const systemSettingsQuery = useQuery({
    queryKey: ['systemToolSettings'],
    queryFn: toolConfigApi.getSystemSettings,
  })

  const asrHubQuery = useQuery({
    queryKey: ['asrHubProviders'],
    queryFn: toolConfigApi.listAsrProviders,
  })

  const customToolsQuery = useQuery({
    queryKey: ['customTools'],
    queryFn: toolConfigApi.listCustomTools,
  })

  const customTemplatesQuery = useQuery({
    queryKey: ['customToolTemplates'],
    queryFn: toolConfigApi.listCustomToolTemplates,
  })

  const diagnosticsQuery = useQuery({
    queryKey: ['envDiagnostics'],
    queryFn: toolConfigApi.getDiagnostics,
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
    void queryClient.invalidateQueries({ queryKey: ['v2AttributionSummary'] })
    void queryClient.invalidateQueries({ queryKey: ['v2WinningGenes'] })
    void queryClient.invalidateQueries({ queryKey: ['v2AsrStatus'] })
    void queryClient.invalidateQueries({ queryKey: ['v2BgmTracks'] })
    void queryClient.invalidateQueries({ queryKey: ['v2CharacterSwap'] })
    void queryClient.invalidateQueries({ queryKey: ['v2SearchProviders'] })
    void queryClient.invalidateQueries({ queryKey: ['v2DiscoveryRuns'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessOverview'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessEvalPresets'] })
    void queryClient.invalidateQueries({ queryKey: ['harnessEvalRuns'] })
    void queryClient.invalidateQueries({ queryKey: ['systemToolSettings'] })
    void queryClient.invalidateQueries({ queryKey: ['asrHubProviders'] })
    void queryClient.invalidateQueries({ queryKey: ['customTools'] })
    void queryClient.invalidateQueries({ queryKey: ['envDiagnostics'] })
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
  const uploadAvatarMut = useMutation({
    mutationFn: ({ accountId, file }: { accountId: string; file: File }) =>
      v2Api.uploadAccountAvatar(accountId, file),
    onSuccess: (acc) => {
      invalidateAll()
      notify('ok', `账号「${acc.name}」已绑定专属主播形象图`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const saveSwapCfgMut = useMutation({
    mutationFn: v2Api.saveCharacterSwapConfig,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `视频换人引擎已切换为：${res.activeDisplayName}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const genSwapClipMut = useMutation({
    mutationFn: v2Api.generateCharacterSwapClip,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', res.message)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const saveSearchCfgMut = useMutation({
    mutationFn: v2Api.saveSearchProviderConfig,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `联网搜索引擎已启用：${res.activeDisplayName}`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const clearSearchCfgMut = useMutation({
    mutationFn: v2Api.clearSearchProviderConfig,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '已清除该搜索引擎 API Key')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const runDiscoveryMut = useMutation({
    mutationFn: v2Api.runTrendDiscovery,
    onSuccess: (r) => {
      invalidateAll()
      notify('ok', `爆品调研完成：已统计 ${r.sourceCount} 条来源，提炼 ${r.candidates.length} 款候选爆品`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const adoptCandidateMut = useMutation({
    mutationFn: (payload: Parameters<typeof v2Api.adoptDiscoveredProduct>[0]) => {
      setAdoptingTitle(payload.title)
      return v2Api.adoptDiscoveredProduct(payload)
    },
    onSuccess: (res) => {
      setAdoptingTitle(null)
      invalidateAll()
      setActiveProductId(res.productId)
      setActiveRoute('campaigns')
      notify('ok', `已将「${res.productTitle}」采纳入单品项目池（选品分 ${res.aiScore}）并跳转车间`)
    },
    onError: (e: Error) => {
      setAdoptingTitle(null)
      notify('err', e.message)
    },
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
  const uploadBgmMut = useMutation({
    mutationFn: (file: File) => v2Api.uploadBgmTrack(file),
    onSuccess: (b) => {
      invalidateAll()
      notify('ok', `真实 BGM「${b.name}」已入曲库并设为默认（${b.durationSec}s）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const deleteBgmMut = useMutation({
    mutationFn: v2Api.deleteBgmTrack,
    onSuccess: () => {
      invalidateAll()
      notify('ok', 'BGM 曲目已删除')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const tweakVariantMut = useMutation({
    mutationFn: ({
      variantId,
      payload,
    }: {
      variantId: string
      payload: Parameters<typeof v2Api.tweakAndRerenderVariant>[1]
    }) => {
      setBusyTweakId(variantId)
      return v2Api.tweakAndRerenderVariant(variantId, payload)
    },
    onSuccess: (v) => {
      setBusyTweakId(null)
      invalidateAll()
      const branchHint = v.parentVariantId
        ? `原已锁定版本保持不变，已另存为新版本 [${v.trackingCode}] v${v.versionNumber ?? 2}`
        : `[${v.trackingCode}] 局部微调重渲完成 (v${v.versionNumber ?? 2}，已清空审核需重审)`
      notify('ok', `${branchHint} · 7 维得分 ${(v.harnessScore ?? 0).toFixed(1)}`)
    },
    onError: (e: Error) => {
      setBusyTweakId(null)
      notify('err', e.message)
    },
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
      const roasText = r.roas != null ? `ROAS ${r.roas}` : r.roasReason || '无投放'
      notify('ok', `已保存单日台账（${r.recordedDate} · ${roasText}）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const startDemoMut = useMutation({
    mutationFn: v2Api.startOfflineDemo,
    onSuccess: (res) => {
      invalidateAll()
      setActiveProductId(res.demoProductId)
      setDemoNotice(res.licenseNotice)
      setActiveRoute('campaigns')
      notify('ok', `离线演示空间已就绪（${res.demoProductTitle}，含 3 个差异开头，零外网请求）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })

  // 统一配置与自由工具中心 Mutations
  const saveSysSettingsMut = useMutation({
    mutationFn: toolConfigApi.updateSystemSettings,
    onSuccess: (res) => {
      invalidateAll()
      notify(
        'ok',
        res.featureFlags.enableOfflineOnlyMode
          ? '系统参数已生效（已开启纯离线隐私模式，禁止外网请求）'
          : '系统运行参数与模块开关已保存并实时生效',
      )
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const saveAsrMut = useMutation({
    mutationFn: toolConfigApi.saveAsrProvider,
    onSuccess: (res) => {
      invalidateAll()
      notify('ok', `ASR 语音转写已切换为：${res.activeDisplayName} (${res.activeModel})`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const clearAsrMut = useMutation({
    mutationFn: toolConfigApi.clearAsrProvider,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '已清除该 ASR 引擎密钥并恢复默认')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const createCustomToolMut = useMutation({
    mutationFn: toolConfigApi.createCustomTool,
    onSuccess: (t) => {
      invalidateAll()
      notify('ok', `自定义工具「${t.name}」已注册（标识 ${t.toolKey}）`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const updateCustomToolMut = useMutation({
    mutationFn: ({
      toolId,
      payload,
    }: {
      toolId: string
      payload: Parameters<typeof toolConfigApi.updateCustomTool>[1]
    }) => toolConfigApi.updateCustomTool(toolId, payload),
    onSuccess: (t) => {
      invalidateAll()
      notify('ok', `自定义工具「${t.name}」已更新`)
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const deleteCustomToolMut = useMutation({
    mutationFn: toolConfigApi.deleteCustomTool,
    onSuccess: () => {
      invalidateAll()
      notify('ok', '自定义工具已删除')
    },
    onError: (e: Error) => notify('err', e.message),
  })
  const invokeCustomToolMut = useMutation({
    mutationFn: ({ toolId, dryRun }: { toolId: string; dryRun: boolean }) => {
      setInvokingToolId(toolId)
      return toolConfigApi.invokeCustomTool(toolId, { dryRun })
    },
    onSuccess: (res) => {
      setInvokingToolId(null)
      setLastInvokeResult(res)
      invalidateAll()
      notify(res.ok ? 'ok' : 'err', `${res.toolName}：${res.message}`)
    },
    onError: (e: Error) => {
      setInvokingToolId(null)
      notify('err', e.message)
    },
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
        onClick={() => setActiveRoute('settings')}
        className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-white px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#f5f5f2]"
      >
        <Settings2 className="h-3.5 w-3.5 text-[#ea580c]" />
        <span className="hidden sm:inline">工具配置</span>
      </button>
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

  const activeProductIsDemo = Boolean(products.find((p) => p.id === activeProductId)?.isDemo === 1)
  const demoBannerNode =
    activeProductIsDemo || demoNotice ? (
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#fde68a] bg-[#fffbeb] px-4 py-1.5 text-[11px] text-[#92400e] sm:px-6">
        <div className="flex items-center gap-2">
          <span className="rounded bg-[#92400e] px-1.5 py-0.5 font-mono text-[10px] font-bold text-white">
            演示隔离模式
          </span>
          <span>
            当前为离线演示素材空间（零外网请求，不进入正式店铺经营排名与推荐）。
          </span>
        </div>
        {demoNotice && (
          <button
            type="button"
            onClick={() => setDemoNotice(null)}
            className="font-semibold underline hover:text-[#78350f]"
          >
            关闭提示
          </button>
        )}
      </div>
    ) : null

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
          customToolsCount: (customToolsQuery.data ?? []).filter((t) => t.enabled).length,
        }}
        featureFlags={systemSettingsQuery.data?.featureFlags}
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
        demoBanner={demoBannerNode}
      >
        {activeRoute === 'cockpit' && (
          <OpsCockpitView
            cockpit={cockpitQuery.data}
            loading={cockpitQuery.isLoading}
            forkingId={forkingId}
            startingDemo={startDemoMut.isPending}
            onNavigate={(t) => setActiveRoute(t)}
            onForkWinner={(vid) => forkWinnerMut.mutate(vid)}
            onStartOfflineDemo={async () => {
              await startDemoMut.mutateAsync()
            }}
          />
        )}

        {activeRoute === 'discovery' && (
          <TrendDiscoveryView
            searchOverview={searchProvidersQuery.data}
            runs={discoveryRunsQuery.data ?? []}
            savingSearchCfg={saveSearchCfgMut.isPending}
            runningDiscovery={runDiscoveryMut.isPending}
            adoptingTitle={adoptingTitle}
            onSaveSearchConfig={(p) => saveSearchCfgMut.mutate(p)}
            onClearSearchConfig={(id) => clearSearchCfgMut.mutate(id)}
            onRunDiscovery={(p) => runDiscoveryMut.mutate(p)}
            onAdoptCandidate={(p) => adoptCandidateMut.mutate(p)}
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
            onUploadAvatar={(accountId, file) => uploadAvatarMut.mutate({ accountId, file })}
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
            bgmTracks={bgmTracksQuery.data ?? []}
            variants={variants}
            templates={metaQuery.data?.templates ?? []}
            buckets={metaQuery.data?.buckets ?? []}
            videoOverview={videoHubQuery.data}
            swapOverview={swapProvidersQuery.data}
            asrStatus={asrStatusQuery.data}
            asrBreakdownResult={asrBreakdownResult}
            uploadingClip={uploadClipMut.isPending}
            uploadingBgm={uploadBgmMut.isPending}
            splittingVideo={splitVideoMut.isPending}
            breakingDownVideo={breakdownVideoMut.isPending}
            generatingAiClip={genAiClipMut.isPending}
            generatingSwap={genSwapClipMut.isPending}
            savingSwapConfig={saveSwapCfgMut.isPending}
            generatingMatrix={batchGenMut.isPending}
            enableCharacterSwap={systemSettingsQuery.data?.featureFlags.enableCharacterSwap ?? true}
            onUploadBgm={(f) => uploadBgmMut.mutate(f)}
            onDeleteBgm={(id) => deleteBgmMut.mutate(id)}
            onSaveSwapConfig={(p) => saveSwapCfgMut.mutate(p)}
            onGenerateSwapClip={(p) => genSwapClipMut.mutate(p)}
            onCopySuccess={(msg) => notify('ok', msg)}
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
            onExperimentCreated={(group) => {
              invalidateAll()
              setActiveRoute('review')
              notify(
                'ok',
                `单变量对照实验「${group.name}」已生成 ${group.variants.length} 版（每版独立短码），可在审片室点击「并排对照实验组」查看`,
              )
            }}
            onGoReview={() => setActiveRoute('review')}
          />
        )}

        {(activeRoute === 'review' || activeRoute === 'calendar') && (
          <ReviewScheduleView
            mode={activeRoute}
            variants={variants}
            accounts={accounts}
            bgmTracks={bgmTracksQuery.data ?? []}
            scheduleSlots={scheduleQuery.data ?? []}
            busyAutoFill={autoFillMut.isPending}
            busyExport={exportScheduleMut.isPending}
            busyRepairId={busyRepairId}
            busyTweakId={busyTweakId}
            onReviewVariant={(id, reviewStatus, reviewNote) =>
              reviewMut.mutate({ id, reviewStatus, reviewNote })
            }
            onRepairVariant={(id, humanFeedback) =>
              repairVariantMut.mutate({ variantId: id, forceRerenderFirst: false, humanFeedback })
            }
            onTweakVariant={(variantId, payload) => tweakVariantMut.mutate({ variantId, payload })}
            onAutoFillSchedule={() => autoFillMut.mutate()}
            onDeleteSlot={(id) => deleteSlotMut.mutate(id)}
            onExportTodayBundles={(d) => exportScheduleMut.mutate(d)}
            onPublicationConfirmed={() => invalidateAll()}
            onNotify={(msg) => notify('ok', msg)}
          />
        )}

        {activeRoute === 'attribution' && (
          <AttributionView
            variants={variants}
            accounts={accounts}
            performances={attributionQuery.data ?? []}
            summary={attributionSummaryQuery.data}
            winningGenes={winningGenesQuery.data}
            includeDemo={includeDemoAttr}
            onToggleIncludeDemo={(next) => setIncludeDemoAttr(next)}
            forkingId={forkingId}
            onRecordPerformance={(p) => addAttrMut.mutate(p)}
            onForkWinner={(vid) => forkWinnerMut.mutate(vid)}
            onDataChanged={() => invalidateAll()}
            onNotify={(msg) => notify('ok', msg)}
          />
        )}

        {activeRoute === 'settings' && (
          <SettingsToolsView
            systemSettings={systemSettingsQuery.data}
            diagnostics={diagnosticsQuery.data}
            asrOverview={asrHubQuery.data}
            llmOverview={llmProvidersQuery.data}
            ttsOverview={ttsHubQuery.data}
            videoOverview={videoHubQuery.data}
            swapOverview={swapProvidersQuery.data}
            searchOverview={searchProvidersQuery.data}
            customTools={customToolsQuery.data ?? []}
            customTemplates={customTemplatesQuery.data ?? []}
            savingSystem={saveSysSettingsMut.isPending}
            savingAsr={saveAsrMut.isPending}
            savingSwap={saveSwapCfgMut.isPending}
            savingSearch={saveSearchCfgMut.isPending}
            savingCustomTool={createCustomToolMut.isPending || updateCustomToolMut.isPending}
            invokingToolId={invokingToolId}
            lastInvokeResult={lastInvokeResult}
            onRefreshDiagnostics={() => void diagnosticsQuery.refetch()}
            onOpenAiHub={(tab) => {
              setAiHubInitialTab(tab)
              setAiHubOpen(true)
            }}
            onSaveSystemSettings={(p) => saveSysSettingsMut.mutate(p)}
            onSaveAsrProvider={(p) => saveAsrMut.mutate(p)}
            onClearAsrProvider={(id) => clearAsrMut.mutate(id)}
            onSaveSwapConfig={(p) => saveSwapCfgMut.mutate(p)}
            onSaveSearchConfig={(p) => saveSearchCfgMut.mutate(p)}
            onClearSearchConfig={(id) => clearSearchCfgMut.mutate(id)}
            onCreateCustomTool={(p) => createCustomToolMut.mutate(p)}
            onUpdateCustomTool={(toolId, payload) => updateCustomToolMut.mutate({ toolId, payload })}
            onDeleteCustomTool={(id) => deleteCustomToolMut.mutate(id)}
            onInvokeCustomTool={(toolId, dryRun) => invokeCustomToolMut.mutate({ toolId, dryRun })}
            onExportConfig={async () => {
              try {
                const bundle = await toolConfigApi.exportConfig()
                const blob = new Blob([JSON.stringify(bundle, null, 2)], {
                  type: 'application/json;charset=utf-8;',
                })
                const url = URL.createObjectURL(blob)
                const link = document.createElement('a')
                link.href = url
                link.download = `merchFlow_config_${new Date().toISOString().slice(0, 10)}.json`
                link.click()
                URL.revokeObjectURL(url)
                notify('ok', '脱敏配置 JSON 已导出（已自动剥离所有 API Key 与敏感 Token）')
              } catch (err) {
                notify('err', err instanceof Error ? err.message : '配置导出失败')
              }
            }}
            onImportConfig={async (bundle, overwriteExistingTools) => {
              try {
                const res = await toolConfigApi.importConfig(bundle, overwriteExistingTools)
                invalidateAll()
                notify(
                  'ok',
                  `配置导入完成：已更新运行参数，导入自定义工具 ${res.importedCustomTools} 个（跳过 ${res.skippedCustomTools} 个）`,
                )
              } catch (err) {
                notify('err', err instanceof Error ? err.message : '配置导入失败')
              }
            }}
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
