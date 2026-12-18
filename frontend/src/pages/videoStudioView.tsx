/** 视频批量工厂视图：实拍素材资产库、中文 TTS 音色路由、模板配置、实时 SSE 编译日志终端与 9:16 真成片画廊 */

import { useEffect, useMemo, useRef, useState } from 'react'
import {
  CheckCircle2,
  Download,
  Film,
  ImagePlus,
  Play,
  RefreshCw,
  Send,
  Terminal,
  Trash2,
  Volume2,
} from 'lucide-react'
import { subscribeRenderTaskEvents } from '../api/merchFlowApi'
import type {
  MediaAssetItem,
  MimoModelMeta,
  ProductItem,
  RenderTaskItem,
  RenderTemplateMeta,
  ScriptVariantItem,
  TtsConfigOverview,
  VoiceOptionMeta,
} from '../types/merchFlowTypes'

interface VideoStudioViewProps {
  products: ProductItem[]
  activeProductId: string
  mediaAssets: MediaAssetItem[]
  scripts: ScriptVariantItem[]
  templates: RenderTemplateMeta[]
  voices: VoiceOptionMeta[]
  mimoModels: MimoModelMeta[]
  mimoVoices: VoiceOptionMeta[]
  ttsConfig: TtsConfigOverview | undefined
  renderTasks: RenderTaskItem[]
  preselectedScriptIds: string[]
  busySubmit: boolean
  uploadingAsset: boolean
  onOpenTtsConfig: () => void
  onChangeProduct: (productId: string) => void
  onUploadAsset: (productId: string, file: File) => void
  onDeleteAsset: (assetId: string) => void
  onSubmitBatchRender: (payload: {
    scriptIds: string[]
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    bgmTone: 'upbeat' | 'warm' | 'minimal'
    voiceProvider: 'auto' | 'mimoTts' | 'edgeTts' | 'offlineSynth'
    voiceName: string
    mimoModel?: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voiceDesignPrompt?: string
    useProductAssets: boolean
    useFastPreviewResolution: boolean
  }) => void
  onRetryTask: (taskId: string) => void
  onRefreshTasks: () => void
  onGoDistribute: (renderTaskId: string) => void
}

export function VideoStudioView({
  products,
  activeProductId,
  mediaAssets,
  scripts,
  templates,
  voices,
  mimoModels,
  mimoVoices,
  ttsConfig,
  renderTasks,
  preselectedScriptIds,
  busySubmit,
  uploadingAsset,
  onOpenTtsConfig,
  onChangeProduct,
  onUploadAsset,
  onDeleteAsset,
  onSubmitBatchRender,
  onRetryTask,
  onRefreshTasks,
  onGoDistribute,
}: VideoStudioViewProps) {
  const assetInputRef = useRef<HTMLInputElement>(null)

  const [selectedIds, setSelectedIds] = useState<string[]>(preselectedScriptIds)
  const [templateId, setTemplateId] = useState<
    'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  >('commerceHighlightV1')
  const [bgmTone, setBgmTone] = useState<'upbeat' | 'warm' | 'minimal'>('upbeat')
  const [voiceProvider, setVoiceProvider] = useState<
    'auto' | 'mimoTts' | 'edgeTts' | 'offlineSynth'
  >('auto')
  const [mimoModel, setMimoModel] = useState<
    'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
  >('mimo-v2.5-tts')
  const [voiceName, setVoiceName] = useState('冰糖')
  const [useProductAssets, setUseProductAssets] = useState(true)
  const [fastPreview, setFastPreview] = useState(true)
  const [activeLogTaskId, setActiveLogTaskId] = useState<string | null>(null)
  const [liveLogsMap, setLiveLogsMap] = useState<Record<string, string[]>>({})
  const [liveProgressMap, setLiveProgressMap] = useState<
    Record<string, { progress: number; status: string; currentStep: string }>
  >({})

  useEffect(() => {
    if (preselectedScriptIds.length > 0) {
      setSelectedIds(preselectedScriptIds)
    } else if (selectedIds.length === 0 && scripts.length > 0) {
      setSelectedIds(scripts.slice(0, 2).map((s) => s.id))
    }
  }, [preselectedScriptIds, scripts])

  useEffect(() => {
    if (!activeLogTaskId && renderTasks.length > 0) {
      setActiveLogTaskId(renderTasks[0].id)
    }
  }, [renderTasks, activeLogTaskId])

  const runningTaskKey = useMemo(
    () =>
      renderTasks
        .filter((t) => t.status === 'queued' || t.status === 'compiling' || t.status === 'rendering')
        .map((t) => t.id)
        .join(','),
    [renderTasks],
  )

  useEffect(() => {
    if (!runningTaskKey) return
    const ids = runningTaskKey.split(',').filter(Boolean)
    const unsubscribes = ids.map((id) =>
      subscribeRenderTaskEvents(id, (payload) => {
        const status = String(payload.status ?? '')
        const progress = Number(payload.progress ?? 0)
        const currentStep = String(payload.currentStep ?? '')
        setLiveProgressMap((prev) => ({
          ...prev,
          [id]: { progress, status, currentStep },
        }))
        if (Array.isArray(payload.logs)) {
          setLiveLogsMap((prev) => ({ ...prev, [id]: payload.logs as string[] }))
        } else if (typeof payload.logLine === 'string') {
          setLiveLogsMap((prev) => ({
            ...prev,
            [id]: [...(prev[id] ?? []), payload.logLine as string],
          }))
        }
        if (status === 'completed' || status === 'failed') {
          onRefreshTasks()
        }
      }),
    )
    return () => {
      unsubscribes.forEach((fn) => fn())
    }
  }, [runningTaskKey, onRefreshTasks])

  const activeTask = renderTasks.find((t) => t.id === activeLogTaskId) ?? renderTasks[0]
  const activeTaskLogs = activeTask
    ? liveLogsMap[activeTask.id]?.length
      ? liveLogsMap[activeTask.id]
      : activeTask.logs
    : []

  const toggleSelect = (id: string) => {
    setSelectedIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  return (
    <div className="space-y-6">
      {/* 顶部：商品实拍素材资产库（支持真实 MP4/MOV/JPG/PNG 混剪入库） */}
      <section className="rounded-2xl border border-[#e4e4df] bg-white p-4">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2 text-xs font-semibold text-[#141413]">
              <ImagePlus className="h-4 w-4 text-[#ea580c]" />
              <span>商品实拍素材资产库</span>
            </div>
            <select
              aria-label="切换实拍素材所属商品"
              value={activeProductId}
              onChange={(e) => onChangeProduct(e.target.value)}
              className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-3 py-1.5 text-xs text-[#141413]"
            >
              {products.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.title}
                </option>
              ))}
            </select>
            <span className="text-xs text-[#62625d]">
              已挂载 <strong className="numTabular text-[#141413]">{mediaAssets.length}</strong> 份实拍素材（MP4/JPG/PNG 将自动自适应裁切混剪）
            </span>
          </div>

          <div className="flex items-center gap-2">
            <input
              ref={assetInputRef}
              type="file"
              accept="video/mp4,video/quicktime,video/webm,image/jpeg,image/png,image/webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0]
                if (f && activeProductId) {
                  onUploadAsset(activeProductId, f)
                  e.target.value = ''
                }
              }}
            />
            <button
              type="button"
              disabled={!activeProductId || uploadingAsset}
              onClick={() => assetInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b] disabled:opacity-50"
            >
              <ImagePlus className="h-3.5 w-3.5" />
              {uploadingAsset ? '正在解析并上传...' : '上传实拍视频 / 商品图'}
            </button>
          </div>
        </div>

        {mediaAssets.length > 0 && (
          <div className="mt-3 flex gap-2.5 overflow-x-auto pb-1">
            {mediaAssets.map((asset) => (
              <div
                key={asset.id}
                className="group relative flex w-44 shrink-0 items-center gap-2.5 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2"
              >
                {asset.thumbUrl ? (
                  <img
                    src={asset.thumbUrl}
                    alt={asset.fileName}
                    className="h-12 w-12 shrink-0 rounded-lg object-cover border border-[#e4e4df]"
                  />
                ) : (
                  <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-lg bg-[#e4e4df] text-[10px] font-mono">
                    {asset.assetType}
                  </div>
                )}
                <div className="min-w-0 flex-1 text-[11px]">
                  <div className="truncate font-semibold text-[#141413]">{asset.fileName}</div>
                  <div className="numTabular text-[#62625d]">
                    {asset.resolution || asset.assetType}
                    {asset.durationSec > 0 ? ` · ${asset.durationSec}s` : ''}
                  </div>
                </div>
                <button
                  type="button"
                  aria-label={`删除素材 ${asset.fileName}`}
                  onClick={() => onDeleteAsset(asset.id)}
                  className="rounded p-1 text-[#a1a1aa] hover:bg-white hover:text-[#b91c1c]"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* 左侧：渲染参数与脚本选择控制台 */}
        <section className="space-y-4 rounded-2xl border border-[#e4e4df] bg-white p-5 lg:col-span-4">
          <div>
            <h3 className="text-sm font-semibold text-[#141413]">纯 FFmpeg 批量渲染配置</h3>
            <p className="mt-0.5 text-xs text-[#62625d]">
              中文 TTS 语音精准对齐分镜时长 + 实拍素材裁切混剪 + xfade 转场 + 闪避混音。
            </p>
          </div>

          {/* 模板卡片 */}
          <div className="space-y-2">
            <div className="text-xs font-semibold text-[#62625d]">1. 视觉模板</div>
            {templates.map((tpl) => {
              const active = tpl.id === templateId
              return (
                <button
                  key={tpl.id}
                  type="button"
                  onClick={() => setTemplateId(tpl.id)}
                  className={`w-full rounded-xl border p-3 text-left transition ${
                    active
                      ? 'border-[#ea580c] bg-[#fff4ed]'
                      : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#141413]">{tpl.name}</span>
                    <span className="rounded border border-[#fed7aa] bg-white px-1.5 py-0.5 text-[10px] font-semibold text-[#ea580c]">
                      {tpl.badge}
                    </span>
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[#62625d]">{tpl.description}</p>
                </button>
              )
            })}
          </div>

          {/* 中文人声 TTS 路由与音色（优先支持小米 MiMo-TTS） */}
          <div className="space-y-2.5 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3">
            <div className="flex items-center justify-between gap-2 text-xs">
              <div className="flex items-center gap-1.5 font-semibold text-[#141413]">
                <Volume2 className="h-3.5 w-3.5 text-[#ea580c]" />
                <span>2. 中文口播语音引擎</span>
              </div>
              <button
                type="button"
                onClick={onOpenTtsConfig}
                className="text-[11px] font-semibold text-[#ea580c] hover:underline"
              >
                {ttsConfig?.hasApiKey ? 'MiMo 已接通 · 配置/试听' : '配置 MiMo API Key'}
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                aria-label="语音引擎模式"
                value={voiceProvider}
                onChange={(e) => {
                  const next = e.target.value as 'auto' | 'mimoTts' | 'edgeTts' | 'offlineSynth'
                  setVoiceProvider(next)
                  if (next === 'edgeTts') {
                    setVoiceName('zh-CN-XiaoxiaoNeural')
                  } else if (next === 'mimoTts' || next === 'auto') {
                    setVoiceName(ttsConfig?.voice || '冰糖')
                  }
                }}
                className="merchFieldInput text-xs"
              >
                <option value="auto">自动（优先小米 MiMo-TTS）</option>
                <option value="mimoTts">小米 MiMo-TTS 系列</option>
                <option value="edgeTts">Edge-TTS 免费人声</option>
                <option value="offlineSynth">离线极速合成轨</option>
              </select>

              {voiceProvider === 'edgeTts' ? (
                <select
                  aria-label="选择 Edge 音色"
                  value={voiceName}
                  onChange={(e) => setVoiceName(e.target.value)}
                  className="merchFieldInput text-xs"
                >
                  {voices.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              ) : (
                <select
                  aria-label="选择 MiMo 模型"
                  value={mimoModel}
                  onChange={(e) =>
                    setMimoModel(
                      e.target.value as
                        | 'mimo-v2.5-tts'
                        | 'mimo-v2.5-tts-voicedesign'
                        | 'mimo-v2.5-tts-voiceclone',
                    )
                  }
                  className="merchFieldInput text-xs"
                >
                  {(mimoModels.length > 0
                    ? mimoModels
                    : [
                        { id: 'mimo-v2.5-tts', name: 'MiMo 预置音色' },
                        { id: 'mimo-v2.5-tts-voicedesign', name: 'MiMo 音色设计' },
                        { id: 'mimo-v2.5-tts-voiceclone', name: 'MiMo 声音克隆' },
                      ]
                  ).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name.split(' (')[0]}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {voiceProvider !== 'edgeTts' && voiceProvider !== 'offlineSynth' && mimoModel === 'mimo-v2.5-tts' && (
              <select
                aria-label="选择小米 MiMo 预置音色"
                value={voiceName}
                onChange={(e) => setVoiceName(e.target.value)}
                className="merchFieldInput text-xs"
              >
                {(mimoVoices.length > 0
                  ? mimoVoices
                  : [{ id: '冰糖', label: '冰糖（甜美活力女声）', style: '' }]
                ).map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* 音频与分辨率 */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="studio-bgm" className="mb-1 block text-xs font-medium text-[#62625d]">
                3. BGM 风格（自动闪避）
              </label>
              <select
                id="studio-bgm"
                value={bgmTone}
                onChange={(e) => setBgmTone(e.target.value as 'upbeat' | 'warm' | 'minimal')}
                className="merchFieldInput text-xs"
              >
                <option value="upbeat">轻快带货节拍</option>
                <option value="warm">温暖生活安利</option>
                <option value="minimal">极简科技测评</option>
              </select>
            </div>
            <div className="space-y-1.5 pt-4 text-xs text-[#141413]">
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={fastPreview}
                  onChange={(e) => setFastPreview(e.target.checked)}
                  className="accent-[#ea580c]"
                />
                <span>540p 极速渲染</span>
              </label>
              <label className="flex cursor-pointer items-center gap-2">
                <input
                  type="checkbox"
                  checked={useProductAssets}
                  onChange={(e) => setUseProductAssets(e.target.checked)}
                  className="accent-[#ea580c]"
                />
                <span>优先使用实拍素材</span>
              </label>
            </div>
          </div>

          {/* 待渲染脚本多选 */}
          <div>
            <div className="mb-1.5 flex items-center justify-between text-xs">
              <span className="font-medium text-[#62625d]">
                4. 选择待渲染脚本（已选 {selectedIds.length}）
              </span>
            </div>
            <div className="max-h-48 space-y-1.5 overflow-y-auto rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-2">
              {scripts.length === 0 ? (
                <div className="py-6 text-center text-xs text-[#62625d]">
                  请先在「爆款实验室」生成分镜脚本
                </div>
              ) : (
                scripts.map((sc) => (
                  <label
                    key={sc.id}
                    className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#e4e4df] bg-white px-2.5 py-2 text-xs"
                  >
                    <input
                      type="checkbox"
                      checked={selectedIds.includes(sc.id)}
                      onChange={() => toggleSelect(sc.id)}
                      className="accent-[#ea580c]"
                    />
                    <span className="truncate font-medium text-[#141413]">{sc.title}</span>
                  </label>
                ))
              )}
            </div>
          </div>

          <button
            type="button"
            disabled={selectedIds.length === 0 || busySubmit}
            onClick={() =>
              onSubmitBatchRender({
                scriptIds: selectedIds,
                templateId,
                bgmTone,
                voiceProvider,
                voiceName,
                mimoModel,
                useProductAssets,
                useFastPreviewResolution: fastPreview,
              })
            }
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#ea580c] px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {busySubmit ? '正在入队...' : `提交 ${selectedIds.length} 条并发 FFmpeg 渲染`}
          </button>
        </section>

        {/* 右侧：成片画廊 + 实时 SSE 编译终端 */}
        <section className="space-y-5 lg:col-span-8">
          <div className="rounded-2xl border border-[#e4e4df] bg-[#141413] p-4 text-[#f4f4f5]">
            <div className="mb-2.5 flex items-center justify-between border-b border-white/10 pb-2">
              <div className="flex items-center gap-2 text-xs font-semibold">
                <Terminal className="h-4 w-4 text-[#fb923c]" />
                <span>FFmpeg FilterGraph 编译日志（SSE 实时流）</span>
                {activeTask && (
                  <span className="rounded bg-white/10 px-2 py-0.5 font-mono text-[11px] text-[#fed7aa]">
                    {activeTask.id}
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={onRefreshTasks}
                className="inline-flex items-center gap-1 rounded bg-white/10 px-2 py-1 text-[11px] text-white/80 hover:bg-white/20"
              >
                <RefreshCw className="h-3 w-3" />
                刷新队列
              </button>
            </div>

            {activeTask?.ffmpegCommand && (
              <div className="mb-2.5 break-all rounded-lg bg-white/5 px-3 py-2 font-mono text-[11px] text-[#fdba74]">
                $ {activeTask.ffmpegCommand}
              </div>
            )}

            <div className="max-h-36 space-y-1 overflow-y-auto font-mono text-xs leading-relaxed text-[#d4d4d8]">
              {activeTaskLogs.length === 0 ? (
                <div className="text-[#71717a]">等待渲染任务提交...</div>
              ) : (
                activeTaskLogs.map((line, i) => <div key={i}>{line}</div>)
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-[#e4e4df] bg-white p-5">
            <div className="mb-4 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Film className="h-4 w-4 text-[#ea580c]" />
                <h3 className="text-sm font-semibold text-[#141413]">
                  渲染任务与 9:16 成片画廊（共 {renderTasks.length} 条）
                </h3>
              </div>
            </div>

            {renderTasks.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#e4e4df] bg-[#fafaf8] py-12 text-center text-xs text-[#62625d]">
                尚无渲染记录，勾选左侧脚本点击「提交并发 FFmpeg 渲染」即可现场合成真 MP4。
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {renderTasks.map((task) => {
                  const live = liveProgressMap[task.id]
                  const status = live?.status ?? task.status
                  const progress = live?.progress ?? task.progress
                  const currentStep = live?.currentStep ?? task.currentStep
                  const isSelected = activeTask?.id === task.id

                  return (
                    <article
                      key={task.id}
                      onClick={() => setActiveLogTaskId(task.id)}
                      className={`cursor-pointer overflow-hidden rounded-xl border transition ${
                        isSelected ? 'border-[#ea580c] ring-2 ring-[#ea580c]/15' : 'border-[#e4e4df]'
                      }`}
                    >
                      <div className="relative aspect-[9/14] bg-[#18181b]">
                        {task.status === 'completed' && task.videoUrl ? (
                          <video
                            src={task.videoUrl}
                            poster={task.coverUrl ?? undefined}
                            controls
                            playsInline
                            preload="metadata"
                            className="h-full w-full object-cover"
                          />
                        ) : (
                          <div className="flex h-full flex-col items-center justify-center p-4 text-center text-white">
                            <span className="numTabular text-2xl font-bold text-[#fb923c]">
                              {progress}%
                            </span>
                            <p className="mt-1.5 text-xs text-white/80">{currentStep}</p>
                            <div className="mt-3 h-1.5 w-32 overflow-hidden rounded-full bg-white/15">
                              <div
                                className="h-full bg-[#ea580c] transition-all"
                                style={{ width: `${progress}%` }}
                              />
                            </div>
                          </div>
                        )}
                      </div>

                      <div className="space-y-2 bg-white p-3 text-xs">
                        <div className="flex items-center justify-between">
                          <span className="font-mono font-semibold text-[#141413]">{task.id}</span>
                          {status === 'completed' ? (
                            <span className="inline-flex items-center gap-1 font-medium text-[#15803d]">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              {(task.durationMs / 1000).toFixed(1)}s
                            </span>
                          ) : status === 'failed' ? (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation()
                                onRetryTask(task.id)
                              }}
                              className="rounded bg-[#fee2e2] px-2 py-0.5 font-semibold text-[#b91c1c]"
                            >
                              重试
                            </button>
                          ) : (
                            <span className="font-medium text-[#ea580c]">渲染中</span>
                          )}
                        </div>

                        {task.qcReport && (
                          <div className="numTabular flex flex-wrap gap-1 text-[11px] text-[#62625d]">
                            <span className="rounded border border-[#e4e4df] bg-[#fafaf8] px-1.5 py-0.5">
                              {task.qcReport.resolution}
                            </span>
                            <span className="rounded border border-[#e4e4df] bg-[#fafaf8] px-1.5 py-0.5">
                              {task.qcReport.durationSec}s
                            </span>
                            <span className="rounded border border-[#e4e4df] bg-[#fafaf8] px-1.5 py-0.5">
                              {task.qcReport.fileSizeKb} KB
                            </span>
                          </div>
                        )}

                        {task.status === 'completed' && task.videoUrl && (
                          <div className="flex gap-1.5 pt-1">
                            <a
                              href={task.videoUrl}
                              download={`${task.id}.mp4`}
                              onClick={(e) => e.stopPropagation()}
                              className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-[#e4e4df] py-1.5 font-medium text-[#141413] hover:bg-[#efefeb]"
                            >
                              <Download className="h-3.5 w-3.5" />
                              下载 MP4
                            </a>
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation()
                                onGoDistribute(task.id)
                              }}
                              className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-[#141413] py-1.5 font-medium text-white hover:bg-[#2d2d2b]"
                            >
                              <Send className="h-3.5 w-3.5" />
                              插件分发
                            </button>
                          </div>
                        )}
                      </div>
                    </article>
                  )
                })}
              </div>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
