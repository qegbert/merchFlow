/** 统一 AI 模型与多厂商语音中心（AI Hub）原生 <dialog>
 *
 * Tab 1：文本大模型（10 大主流厂商一键填 Key 即用）
 * Tab 2：语音合成 TTS Hub（小米 MiMo / OpenAI TTS / 硅基流动 CosyVoice / MiniMax / 免费 Edge-TTS / 自定义兼容，平等可插拔）
 */

import { useEffect, useId, useRef, useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  Cpu,
  Eye,
  EyeOff,
  Film,
  KeyRound,
  Play,
  PlugZap,
  Trash2,
  Upload,
  Volume2,
  X,
} from 'lucide-react'
import type { LlmProvidersOverview, LlmTestResult, TtsPreviewResult } from '../types/merchFlowTypes'
import type { TtsHubOverview, VideoHubOverview } from '../types/v2Types'

interface AiHubDialogProps {
  open: boolean
  initialTab?: 'llm' | 'tts' | 'video'
  llmOverview: LlmProvidersOverview | undefined
  ttsOverview: TtsHubOverview | undefined
  videoOverview: VideoHubOverview | undefined
  savingLlm: boolean
  testingLlm: boolean
  llmTestResult: LlmTestResult | null
  savingTts: boolean
  previewingTts: boolean
  uploadingCloneSample: boolean
  ttsPreviewResult: TtsPreviewResult | null
  savingVideo: boolean
  onClose: () => void
  onSaveLlm: (payload: {
    providerId: string
    apiKey: string
    model?: string
    apiBase?: string
    activate: boolean
  }) => void
  onActivateLlm: (providerId: string) => void
  onClearLlm: (providerId: string) => void
  onTestLlm: (payload: { providerId: string; apiKey: string; model?: string; apiBase?: string }) => void
  onResetLlmTest: () => void
  onSaveTts: (payload: {
    providerId: string
    apiKey: string
    apiBase?: string
    model?: string
    voice?: string
    voiceDesignPrompt?: string
    optimizeTextPreview?: boolean
    audioFormat?: 'wav' | 'mp3'
    activate: boolean
  }) => void
  onClearTts: (providerId: string) => void
  onUploadCloneSample: (file: File) => void
  onPreviewTts: (payload: {
    providerId: string
    text: string
    apiKey?: string
    apiBase?: string
    model?: string
    voice?: string
    voiceDesignPrompt?: string
    optimizeTextPreview?: boolean
  }) => void
  onResetTtsPreview: () => void
  onSaveVideo: (payload: {
    providerId: string
    apiKey: string
    apiBase?: string
    model?: string
    aspectRatio: '9:16' | '16:9' | '1:1'
    durationSec: number
    resolution: '480p' | '720p' | '1080p'
    activate: boolean
  }) => void
  onActivateVideo: (providerId: string) => void
  onClearVideo: (providerId: string) => void
}

export function AiHubDialog({
  open,
  initialTab = 'llm',
  llmOverview,
  ttsOverview,
  videoOverview,
  savingLlm,
  testingLlm,
  llmTestResult,
  savingTts,
  previewingTts,
  uploadingCloneSample,
  ttsPreviewResult,
  savingVideo,
  onClose,
  onSaveLlm,
  onActivateLlm,
  onClearLlm,
  onTestLlm,
  onResetLlmTest,
  onSaveTts,
  onClearTts,
  onUploadCloneSample,
  onPreviewTts,
  onResetTtsPreview,
  onSaveVideo,
  onActivateVideo,
  onClearVideo,
}: AiHubDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const cloneInputRef = useRef<HTMLInputElement>(null)
  const titleId = useId()

  const [tab, setTab] = useState<'llm' | 'tts' | 'video'>(initialTab)

  // 文本大模型表单状态
  const llmProviders = llmOverview?.providers ?? []
  const [selectedLlmId, setSelectedLlmId] = useState('deepseek')
  const [llmKey, setLlmKey] = useState('')
  const [showLlmKey, setShowLlmKey] = useState(false)
  const [llmModel, setLlmModel] = useState('')
  const [llmBase, setLlmBase] = useState('')
  const [showLlmAdv, setShowLlmAdv] = useState(false)

  // 多厂商语音合成表单状态
  const ttsProviders = ttsOverview?.providers ?? []
  const [selectedTtsId, setSelectedTtsId] = useState('mimo')
  const [ttsKey, setTtsKey] = useState('')
  const [showTtsKey, setShowTtsKey] = useState(false)
  const [ttsModel, setTtsModel] = useState('')
  const [ttsVoice, setTtsVoice] = useState('')
  const [ttsBase, setTtsBase] = useState('')
  const [showTtsAdv, setShowTtsAdv] = useState(false)
  const [ttsDesignPrompt, setTtsDesignPrompt] = useState('')
  const [ttsOptimize, setTtsOptimize] = useState(false)
  const [ttsPreviewText, setTtsPreviewText] = useState(
    '姐妹们看过来！这款无线便携榨汁杯 40 秒就能喝上鲜果汁，限时只要三十九块九！',
  )

  // 多厂商视频大模型表单状态
  const videoProviders = videoOverview?.providers ?? []
  const [selectedVideoId, setSelectedVideoId] = useState('doubaoVideo')
  const [videoKey, setVideoKey] = useState('')
  const [showVideoKey, setShowVideoKey] = useState(false)
  const [videoModel, setVideoModel] = useState('')
  const [videoBase, setVideoBase] = useState('')
  const [showVideoAdv, setShowVideoAdv] = useState(false)
  const [videoRatio, setVideoRatio] = useState<'9:16' | '16:9' | '1:1'>('9:16')
  const [videoDuration, setVideoDuration] = useState(5)
  const [videoRes, setVideoRes] = useState<'480p' | '720p' | '1080p'>('720p')

  const currentLlm = llmProviders.find((p) => p.providerId === selectedLlmId) ?? llmProviders[0]
  const currentTts = ttsProviders.find((p) => p.providerId === selectedTtsId) ?? ttsProviders[0]
  const currentVideo =
    videoProviders.find((p) => p.providerId === selectedVideoId) ?? videoProviders[0]

  useEffect(() => {
    if (!open) return
    setTab(initialTab)
    onResetLlmTest()
    onResetTtsPreview()

    if (llmOverview) {
      const initLlm = llmOverview.activeProviderId !== 'builtin' ? llmOverview.activeProviderId : 'deepseek'
      setSelectedLlmId(initLlm)
      const p = llmOverview.providers.find((x) => x.providerId === initLlm)
      if (p) {
        setLlmModel(p.configuredModel || p.defaultModel)
        setLlmBase(p.configuredBaseUrl || p.defaultBaseUrl)
        setShowLlmAdv(initLlm === 'custom')
      }
      setLlmKey('')
    }

    if (ttsOverview) {
      const initTts = ttsOverview.activeProviderId || 'mimo'
      setSelectedTtsId(initTts)
      const t = ttsOverview.providers.find((x) => x.providerId === initTts)
      if (t) {
        setTtsModel(t.configuredModel || t.defaultModel)
        setTtsVoice(t.configuredVoice || t.defaultVoice)
        setTtsBase(t.configuredBaseUrl || t.defaultBaseUrl)
        setTtsDesignPrompt(t.voiceDesignPrompt)
        setTtsOptimize(t.optimizeTextPreview)
        setShowTtsAdv(initTts === 'customTts')
      }
      setTtsKey('')
    }

    if (videoOverview) {
      const initVid = videoOverview.activeProviderId !== 'none' ? videoOverview.activeProviderId : 'doubaoVideo'
      setSelectedVideoId(initVid)
      const v = videoOverview.providers.find((x) => x.providerId === initVid)
      if (v) {
        setVideoModel(v.configuredModel || v.defaultModel)
        setVideoBase(v.configuredBaseUrl || v.defaultBaseUrl)
        setVideoRatio(v.aspectRatio || '9:16')
        setVideoDuration(v.durationSec || 5)
        setVideoRes(v.resolution || '720p')
        setShowVideoAdv(initVid === 'customVideo')
      }
      setVideoKey('')
    }
  }, [open, initialTab])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    else if (!open && dialog.open) dialog.close()
  }, [open])

  // Safari 外部点击关闭兼容兜底
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return
    let pressedOut = false
    const outside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect()
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom
    }
    const down = (e: PointerEvent) => {
      pressedOut = outside(e)
    }
    const up = (e: PointerEvent) => {
      if (pressedOut && outside(e)) dialog.close()
    }
    dialog.addEventListener('pointerdown', down)
    dialog.addEventListener('pointerup', up)
    return () => {
      dialog.removeEventListener('pointerdown', down)
      dialog.removeEventListener('pointerup', up)
    }
  }, [])

  const pickLlm = (pid: string) => {
    setSelectedLlmId(pid)
    setLlmKey('')
    onResetLlmTest()
    const item = llmProviders.find((p) => p.providerId === pid)
    if (item) {
      setLlmModel(item.configuredModel || item.defaultModel)
      setLlmBase(item.configuredBaseUrl || item.defaultBaseUrl)
      setShowLlmAdv(pid === 'custom')
    }
  }

  const pickTts = (pid: string) => {
    setSelectedTtsId(pid)
    setTtsKey('')
    onResetTtsPreview()
    const item = ttsProviders.find((p) => p.providerId === pid)
    if (item) {
      setTtsModel(item.configuredModel || item.defaultModel)
      setTtsVoice(item.configuredVoice || item.defaultVoice)
      setTtsBase(item.configuredBaseUrl || item.defaultBaseUrl)
      setTtsDesignPrompt(item.voiceDesignPrompt)
      setTtsOptimize(item.optimizeTextPreview)
      setShowTtsAdv(pid === 'customTts')
    }
  }

  const pickVideo = (pid: string) => {
    setSelectedVideoId(pid)
    setVideoKey('')
    const item = videoProviders.find((v) => v.providerId === pid)
    if (item) {
      setVideoModel(item.configuredModel || item.defaultModel)
      setVideoBase(item.configuredBaseUrl || item.defaultBaseUrl)
      setVideoRatio(item.aspectRatio || '9:16')
      setVideoDuration(item.durationSec || 5)
      setVideoRes(item.resolution || '720p')
      setShowVideoAdv(pid === 'customVideo')
    }
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="merchDialog"
      style={{ width: 'min(800px, calc(100vw - 2rem))' }}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = ''
        onClose()
      }}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      {/* 顶部标题与双能力切换 */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#e4e4df] px-6 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#141413] text-[#fb923c]">
            <Cpu className="h-4 w-4" />
          </span>
          <div>
            <h1 id={titleId} className="text-base font-semibold text-[#141413]">
              多厂商 AI 模型与语音中心（AI Hub）
            </h1>
            <p className="text-xs text-[#62625d]">
              自由配置任意厂商 API Key；各带货账号可在「账号矩阵」中独立绑定不同语音厂商与音色
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="关闭弹窗"
          className="rounded-lg p-1.5 text-[#62625d] hover:bg-[#efefeb]"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="flex w-full flex-wrap gap-2 pt-1">
          <button
            type="button"
            onClick={() => setTab('llm')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
              tab === 'llm'
                ? 'bg-[#141413] text-white'
                : 'border border-[#e4e4df] bg-[#fafaf8] text-[#62625d] hover:bg-[#efefeb]'
            }`}
          >
            <KeyRound className="h-3.5 w-3.5 text-[#fb923c]" />
            文本大模型（{llmOverview?.usingExternalLlm ? llmOverview.activeDisplayName.split('（')[0] : '本地兜底'}）
          </button>
          <button
            type="button"
            onClick={() => setTab('tts')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
              tab === 'tts'
                ? 'bg-[#141413] text-white'
                : 'border border-[#e4e4df] bg-[#fafaf8] text-[#62625d] hover:bg-[#efefeb]'
            }`}
          >
            <Volume2 className="h-3.5 w-3.5 text-[#fb923c]" />
            语音合成 TTS（{ttsOverview?.activeDisplayName.split('（')[0] ?? 'Edge-TTS'}）
          </button>
          <button
            type="button"
            onClick={() => setTab('video')}
            className={`inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold transition ${
              tab === 'video'
                ? 'bg-[#141413] text-white'
                : 'border border-[#e4e4df] bg-[#fafaf8] text-[#62625d] hover:bg-[#efefeb]'
            }`}
          >
            <Film className="h-3.5 w-3.5 text-[#fb923c]" />
            视频大模型（{videoOverview?.usingVideoModel ? videoOverview.activeDisplayName.split('（')[0] : '未配置'}）
          </button>
        </div>
      </div>

      <div className="overflow-y-auto px-6 py-5">
        {/* ================= Tab 1: 文本大模型 ================= */}
        {tab === 'llm' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#62625d]">选择主流文本大模型厂商（选厂商填 Key 即用）</span>
              {llmOverview?.usingExternalLlm && (
                <button
                  type="button"
                  onClick={() => onActivateLlm('builtin')}
                  className="text-[#62625d] underline hover:text-[#141413]"
                >
                  切回本地免 Key 兜底
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
              {llmProviders.map((p) => (
                <button
                  key={p.providerId}
                  type="button"
                  onClick={() => pickLlm(p.providerId)}
                  className={`rounded-xl border p-2.5 text-left transition ${
                    p.providerId === selectedLlmId
                      ? 'border-[#ea580c] bg-[#fff4ed]'
                      : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[10px] text-[#62625d]">
                    <span>{p.region}</span>
                    {p.isActive ? (
                      <span className="h-2 w-2 rounded-full bg-[#15803d]" />
                    ) : p.hasApiKey ? (
                      <span className="h-2 w-2 rounded-full bg-[#ea580c]" />
                    ) : null}
                  </div>
                  <div className="mt-1 truncate text-xs font-semibold text-[#141413]">
                    {p.displayName.split('（')[0]}
                  </div>
                  <div className="truncate font-mono text-[10px] text-[#62625d]">{p.configuredModel}</div>
                </button>
              ))}
            </div>

            {currentLlm && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  onSaveLlm({
                    providerId: currentLlm.providerId,
                    apiKey: llmKey.trim(),
                    model: llmModel.trim() || currentLlm.defaultModel,
                    apiBase: showLlmAdv && llmBase.trim() ? llmBase.trim() : undefined,
                    activate: true,
                  })
                }}
                className="space-y-3.5 rounded-2xl border border-[#e4e4df] bg-[#fafaf8] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-[#141413]">{currentLlm.displayName}</div>
                    <p className="text-xs text-[#62625d]">{currentLlm.docHint}</p>
                  </div>
                  {currentLlm.hasApiKey && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#dcfce7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#15803d]">
                      <CheckCircle2 className="h-3 w-3" />
                      {currentLlm.maskedApiKey}
                    </span>
                  )}
                </div>

                <div className="relative">
                  <input
                    type={showLlmKey ? 'text' : 'password'}
                    required={!currentLlm.hasApiKey}
                    value={llmKey}
                    onChange={(e) => setLlmKey(e.target.value)}
                    placeholder={
                      currentLlm.hasApiKey
                        ? `已保存 ${currentLlm.maskedApiKey}（留空沿用当前密钥）`
                        : currentLlm.keyPlaceholder
                    }
                    className="merchFieldInput pr-10 font-mono text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => setShowLlmKey((v) => !v)}
                    className="absolute top-1/2 right-2.5 -translate-y-1/2 text-[#62625d]"
                  >
                    {showLlmKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {currentLlm.models.map((m) => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setLlmModel(m)}
                      className={`rounded-lg border px-2.5 py-1 font-mono text-[11px] ${
                        llmModel === m
                          ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#ea580c]'
                          : 'border-[#e4e4df] bg-white text-[#62625d]'
                      }`}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                <input
                  type="text"
                  value={llmModel}
                  onChange={(e) => setLlmModel(e.target.value)}
                  className="merchFieldInput font-mono text-xs"
                />

                <div>
                  <button
                    type="button"
                    onClick={() => setShowLlmAdv((v) => !v)}
                    className="inline-flex items-center gap-1 text-xs text-[#62625d] hover:text-[#141413]"
                  >
                    <ChevronDown className={`h-3.5 w-3.5 ${showLlmAdv ? 'rotate-180' : ''}`} />
                    高级：自定义 Base URL
                  </button>
                  {showLlmAdv && (
                    <input
                      type="url"
                      value={llmBase}
                      onChange={(e) => setLlmBase(e.target.value)}
                      className="merchFieldInput mt-1.5 font-mono text-xs"
                    />
                  )}
                </div>

                {llmTestResult && (
                  <div
                    className={`rounded-xl border px-3 py-2 text-xs ${
                      llmTestResult.ok
                        ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                        : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                    }`}
                  >
                    {llmTestResult.ok ? '✓ ' : '× '}
                    {llmTestResult.message} ({llmTestResult.latencyMs}ms)
                  </div>
                )}

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e4e4df] pt-3">
                  <div className="flex gap-2">
                    <button
                      type="button"
                      disabled={testingLlm || (!llmKey.trim() && !currentLlm.hasApiKey)}
                      onClick={() =>
                        onTestLlm({
                          providerId: currentLlm.providerId,
                          apiKey: llmKey.trim(),
                          model: llmModel.trim() || currentLlm.defaultModel,
                          apiBase: showLlmAdv && llmBase.trim() ? llmBase.trim() : undefined,
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs font-medium text-[#141413]"
                    >
                      <PlugZap className="h-3.5 w-3.5 text-[#ea580c]" />
                      {testingLlm ? '测试中...' : '测试连通性'}
                    </button>
                    {currentLlm.hasApiKey && (
                      <button
                        type="button"
                        onClick={() => onClearLlm(currentLlm.providerId)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] bg-white px-2.5 py-1.5 text-xs text-[#b91c1c]"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        清除
                      </button>
                    )}
                  </div>
                  <button
                    type="submit"
                    disabled={savingLlm || (!llmKey.trim() && !currentLlm.hasApiKey)}
                    className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    {savingLlm ? '保存中...' : '保存并启用该文本模型'}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {/* ================= Tab 2: 多厂商语音合成 TTS Hub ================= */}
        {tab === 'tts' && (
          <div className="space-y-4">
            <div className="text-xs font-semibold text-[#62625d]">
              选择任意语音合成厂商（已配置好的厂商均可在「账号矩阵」按账号自由绑定不同音色）
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {ttsProviders.map((t) => (
                <button
                  key={t.providerId}
                  type="button"
                  onClick={() => pickTts(t.providerId)}
                  className={`rounded-xl border p-3 text-left transition ${
                    t.providerId === selectedTtsId
                      ? 'border-[#ea580c] bg-[#fff4ed]'
                      : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[10px] text-[#62625d]">
                    <span>{t.region}</span>
                    {t.isActive ? (
                      <span className="rounded bg-[#dcfce7] px-1.5 py-0.5 font-semibold text-[#15803d]">
                        默认
                      </span>
                    ) : t.hasApiKey ? (
                      <span className="rounded bg-[#fff4ed] px-1.5 py-0.5 font-semibold text-[#ea580c]">
                        可用
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-1 text-xs font-semibold text-[#141413]">{t.displayName}</div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-[#62625d]">
                    {t.configuredModel} · {t.configuredVoice}
                  </div>
                </button>
              ))}
            </div>

            {currentTts && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  onSaveTts({
                    providerId: currentTts.providerId,
                    apiKey: ttsKey.trim(),
                    apiBase: showTtsAdv && ttsBase.trim() ? ttsBase.trim() : undefined,
                    model: ttsModel.trim() || currentTts.defaultModel,
                    voice: ttsVoice.trim() || currentTts.defaultVoice,
                    voiceDesignPrompt: ttsDesignPrompt.trim(),
                    optimizeTextPreview: ttsOptimize,
                    audioFormat: 'wav',
                    activate: true,
                  })
                }}
                className="space-y-3.5 rounded-2xl border border-[#e4e4df] bg-[#fafaf8] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-[#141413]">{currentTts.displayName}</div>
                    <p className="text-xs text-[#62625d]">{currentTts.docHint}</p>
                  </div>
                  {currentTts.hasApiKey && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#dcfce7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#15803d]">
                      <CheckCircle2 className="h-3 w-3" />
                      {currentTts.maskedApiKey}
                    </span>
                  )}
                </div>

                {currentTts.requiresApiKey && (
                  <div className="relative">
                    <input
                      type={showTtsKey ? 'text' : 'password'}
                      required={!currentTts.hasApiKey}
                      value={ttsKey}
                      onChange={(e) => setTtsKey(e.target.value)}
                      placeholder={
                        currentTts.hasApiKey
                          ? `已保存 ${currentTts.maskedApiKey}（留空沿用）`
                          : currentTts.keyPlaceholder
                      }
                      className="merchFieldInput pr-10 font-mono text-xs"
                    />
                    <button
                      type="button"
                      onClick={() => setShowTtsKey((v) => !v)}
                      className="absolute top-1/2 right-2.5 -translate-y-1/2 text-[#62625d]"
                    >
                      {showTtsKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                )}

                {/* 模型与默认音色选择 */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label className="mb-1 block text-xs font-medium text-[#62625d]">语音模型</label>
                    <select
                      value={ttsModel}
                      onChange={(e) => setTtsModel(e.target.value)}
                      className="merchFieldInput font-mono text-xs"
                    >
                      {currentTts.models.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  </div>

                  {ttsModel !== 'mimo-v2.5-tts-voicedesign' && ttsModel !== 'mimo-v2.5-tts-voiceclone' && (
                    <div>
                      <label className="mb-1 block text-xs font-medium text-[#62625d]">默认音色</label>
                      <select
                        value={ttsVoice}
                        onChange={(e) => setTtsVoice(e.target.value)}
                        className="merchFieldInput text-xs"
                      >
                        {currentTts.voices.map((v) => (
                          <option key={v.id} value={v.id}>
                            {v.label}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                {/* 仅当所选厂商与模型支持音色设计时展示 */}
                {currentTts.supportsVoiceDesign && ttsModel === 'mimo-v2.5-tts-voicedesign' && (
                  <div className="space-y-2 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3">
                    <label className="block text-xs font-semibold text-[#141413]">
                      自然语言音色设计描述
                    </label>
                    <textarea
                      rows={2}
                      value={ttsDesignPrompt}
                      onChange={(e) => setTtsDesignPrompt(e.target.value)}
                      className="merchFieldInput text-xs"
                    />
                    <label className="flex items-center gap-2 text-xs text-[#141413]">
                      <input
                        type="checkbox"
                        checked={ttsOptimize}
                        onChange={(e) => setTtsOptimize(e.target.checked)}
                        className="accent-[#ea580c]"
                      />
                      <span>开启 optimize_text_preview（智能播报文本润色）</span>
                    </label>
                  </div>
                )}

                {/* 仅当所选厂商与模型支持声音克隆时展示 */}
                {currentTts.supportsVoiceClone && ttsModel === 'mimo-v2.5-tts-voiceclone' && (
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e4e4df] bg-white p-3 text-xs">
                    <span>
                      {currentTts.hasVoiceCloneSample
                        ? `已上传样本：${currentTts.voiceCloneSampleName}`
                        : '请上传 5~15 秒 MP3 / WAV 人声样本'}
                    </span>
                    <input
                      ref={cloneInputRef}
                      type="file"
                      accept=".mp3,.wav,audio/mpeg,audio/wav"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0]
                        if (f) {
                          onUploadCloneSample(f)
                          e.target.value = ''
                        }
                      }}
                    />
                    <button
                      type="button"
                      disabled={uploadingCloneSample}
                      onClick={() => cloneInputRef.current?.click()}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#141413] px-3 py-1.5 font-semibold text-white"
                    >
                      <Upload className="h-3.5 w-3.5" />
                      {uploadingCloneSample ? '上传中...' : '上传样本'}
                    </button>
                  </div>
                )}

                <div>
                  <button
                    type="button"
                    onClick={() => setShowTtsAdv((v) => !v)}
                    className="inline-flex items-center gap-1 text-xs text-[#62625d] hover:text-[#141413]"
                  >
                    <ChevronDown className={`h-3.5 w-3.5 ${showTtsAdv ? 'rotate-180' : ''}`} />
                    高级：自定义接口地址（适合本地 GPT-SoVITS / Fish Speech / 中转站）
                  </button>
                  {showTtsAdv && (
                    <input
                      type="url"
                      value={ttsBase}
                      onChange={(e) => setTtsBase(e.target.value)}
                      className="merchFieldInput mt-1.5 font-mono text-xs"
                    />
                  )}
                </div>

                {/* 多厂商通用实时试听栏 */}
                <div className="space-y-2 rounded-xl border border-[#e4e4df] bg-white p-3">
                  <div className="flex gap-2">
                    <input
                      type="text"
                      value={ttsPreviewText}
                      onChange={(e) => setTtsPreviewText(e.target.value)}
                      className="merchFieldInput text-xs"
                    />
                    <button
                      type="button"
                      disabled={previewingTts || (currentTts.requiresApiKey && !ttsKey.trim() && !currentTts.hasApiKey)}
                      onClick={() =>
                        onPreviewTts({
                          providerId: currentTts.providerId,
                          text: ttsPreviewText,
                          apiKey: ttsKey.trim(),
                          apiBase: showTtsAdv && ttsBase.trim() ? ttsBase.trim() : undefined,
                          model: ttsModel,
                          voice: ttsVoice,
                          voiceDesignPrompt: ttsDesignPrompt,
                          optimizeTextPreview: ttsOptimize,
                        })
                      }
                      className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#ea580c] bg-[#fff4ed] px-3.5 py-2 text-xs font-semibold text-[#c2410c] disabled:opacity-50"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {previewingTts ? '合成中...' : '试听'}
                    </button>
                  </div>
                  {ttsPreviewResult && (
                    <div
                      className={`rounded-lg border p-2 text-xs ${
                        ttsPreviewResult.ok
                          ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                          : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                      }`}
                    >
                      <div>{ttsPreviewResult.message}</div>
                      {ttsPreviewResult.audioUrl && (
                        <audio controls autoPlay src={ttsPreviewResult.audioUrl} className="mt-1.5 h-8 w-full" />
                      )}
                    </div>
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e4e4df] pt-3">
                  {currentTts.requiresApiKey && currentTts.hasApiKey ? (
                    <button
                      type="button"
                      onClick={() => onClearTts(currentTts.providerId)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] bg-white px-2.5 py-1.5 text-xs text-[#b91c1c]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      清除 Key
                    </button>
                  ) : (
                    <span />
                  )}
                  <button
                    type="submit"
                    disabled={savingTts}
                    className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    {savingTts ? '保存中...' : `保存并设为默认语音（${currentTts.displayName.split('（')[0]}）`}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}

        {/* ================= Tab 3: 多厂商视频生成大模型（Video Gen Hub） ================= */}
        {tab === 'video' && (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-[#62625d]">
                选择主流视频生成大模型（文生视频 T2V / 商品图生视频 I2V，选厂商填 API Key 即用）
              </span>
              {videoOverview?.usingVideoModel && (
                <button
                  type="button"
                  onClick={() => onActivateVideo('none')}
                  className="text-[#62625d] underline hover:text-[#141413]"
                >
                  停用（仅使用实拍素材）
                </button>
              )}
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {videoProviders.map((v) => (
                <button
                  key={v.providerId}
                  type="button"
                  onClick={() => pickVideo(v.providerId)}
                  className={`rounded-xl border p-2.5 text-left transition ${
                    v.providerId === selectedVideoId
                      ? 'border-[#ea580c] bg-[#fff4ed]'
                      : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                  }`}
                >
                  <div className="flex items-center justify-between text-[10px] text-[#62625d]">
                    <span>{v.region}</span>
                    {v.isActive ? (
                      <span className="rounded bg-[#dcfce7] px-1.5 py-0.5 font-semibold text-[#15803d]">
                        生效中
                      </span>
                    ) : v.hasApiKey ? (
                      <span className="h-2 w-2 rounded-full bg-[#ea580c]" />
                    ) : null}
                  </div>
                  <div className="mt-1 truncate text-xs font-semibold text-[#141413]">
                    {v.displayName.split('（')[0]}
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-[#62625d]">
                    {v.configuredModel}
                  </div>
                </button>
              ))}
            </div>

            {currentVideo && (
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  onSaveVideo({
                    providerId: currentVideo.providerId,
                    apiKey: videoKey.trim(),
                    apiBase: showVideoAdv && videoBase.trim() ? videoBase.trim() : undefined,
                    model: videoModel.trim() || currentVideo.defaultModel,
                    aspectRatio: videoRatio,
                    durationSec: videoDuration,
                    resolution: videoRes,
                    activate: true,
                  })
                }}
                className="space-y-3.5 rounded-2xl border border-[#e4e4df] bg-[#fafaf8] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-semibold text-[#141413]">
                      {currentVideo.displayName}
                    </div>
                    <p className="text-xs text-[#62625d]">{currentVideo.docHint}</p>
                  </div>
                  {currentVideo.hasApiKey && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-[#dcfce7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#15803d]">
                      <CheckCircle2 className="h-3 w-3" />
                      {currentVideo.maskedApiKey}
                    </span>
                  )}
                </div>

                <div className="relative">
                  <input
                    type={showVideoKey ? 'text' : 'password'}
                    required={currentVideo.providerId !== 'customVideo' && !currentVideo.hasApiKey}
                    value={videoKey}
                    onChange={(e) => setVideoKey(e.target.value)}
                    placeholder={
                      currentVideo.hasApiKey
                        ? `已保存 ${currentVideo.maskedApiKey}（留空沿用当前密钥）`
                        : currentVideo.keyPlaceholder
                    }
                    className="merchFieldInput pr-10 font-mono text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => setShowVideoKey((val) => !val)}
                    className="absolute top-1/2 right-2.5 -translate-y-1/2 text-[#62625d]"
                  >
                    {showVideoKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>

                {/* 模型快选 + 可手填自定义接入点 ID */}
                <div className="space-y-2">
                  <div className="flex flex-wrap gap-1.5">
                    {currentVideo.models.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setVideoModel(m.id)}
                        className={`rounded-lg border px-2.5 py-1 text-[11px] ${
                          videoModel === m.id
                            ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#ea580c]'
                            : 'border-[#e4e4df] bg-white text-[#62625d]'
                        }`}
                      >
                        {m.name}
                      </button>
                    ))}
                  </div>
                  <input
                    type="text"
                    value={videoModel}
                    onChange={(e) => setVideoModel(e.target.value)}
                    placeholder="模型 ID 或方舟接入点 ep-xxxx"
                    className="merchFieldInput font-mono text-xs"
                  />
                </div>

                {/* 默认输出画幅、时长与清晰度 */}
                <div className="grid grid-cols-3 gap-3">
                  <label className="block text-xs">
                    <span className="mb-1 block text-[#62625d]">默认画幅</span>
                    <select
                      value={videoRatio}
                      onChange={(e) => setVideoRatio(e.target.value as '9:16' | '16:9' | '1:1')}
                      className="merchFieldInput text-xs"
                    >
                      <option value="9:16">9:16 竖屏带货</option>
                      <option value="16:9">16:9 横屏</option>
                      <option value="1:1">1:1 方屏</option>
                    </select>
                  </label>
                  <label className="block text-xs">
                    <span className="mb-1 block text-[#62625d]">单镜头时长 (秒)</span>
                    <select
                      value={videoDuration}
                      onChange={(e) => setVideoDuration(Number(e.target.value))}
                      className="merchFieldInput numTabular text-xs"
                    >
                      <option value={5}>5 秒（标准镜头）</option>
                      <option value={6}>6 秒</option>
                      <option value={8}>8 秒</option>
                      <option value={10}>10 秒</option>
                    </select>
                  </label>
                  <label className="block text-xs">
                    <span className="mb-1 block text-[#62625d]">清晰度</span>
                    <select
                      value={videoRes}
                      onChange={(e) => setVideoRes(e.target.value as '480p' | '720p' | '1080p')}
                      className="merchFieldInput text-xs"
                    >
                      <option value="480p">480p 快速</option>
                      <option value="720p">720p 推荐</option>
                      <option value="1080p">1080p 高清</option>
                    </select>
                  </label>
                </div>

                <div>
                  <button
                    type="button"
                    onClick={() => setShowVideoAdv((v) => !v)}
                    className="inline-flex items-center gap-1 text-xs text-[#62625d] hover:text-[#141413]"
                  >
                    <ChevronDown className={`h-3.5 w-3.5 ${showVideoAdv ? 'rotate-180' : ''}`} />
                    高级：自定义接口地址 Base URL（支持 ComfyUI / 中转站）
                  </button>
                  {showVideoAdv && (
                    <input
                      type="url"
                      value={videoBase}
                      onChange={(e) => setVideoBase(e.target.value)}
                      className="merchFieldInput mt-1.5 font-mono text-xs"
                    />
                  )}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e4e4df] pt-3">
                  {currentVideo.hasApiKey ? (
                    <button
                      type="button"
                      onClick={() => onClearVideo(currentVideo.providerId)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] bg-white px-2.5 py-1.5 text-xs text-[#b91c1c]"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      清除 Key
                    </button>
                  ) : (
                    <span />
                  )}
                  <button
                    type="submit"
                    disabled={
                      savingVideo ||
                      (currentVideo.providerId !== 'customVideo' &&
                        !videoKey.trim() &&
                        !currentVideo.hasApiKey)
                    }
                    className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
                  >
                    {savingVideo
                      ? '保存中...'
                      : `保存并启用视频模型（${currentVideo.displayName.split('（')[0]}）`}
                  </button>
                </div>
              </form>
            )}
          </div>
        )}
      </div>
    </dialog>
  )
}
