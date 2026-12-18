/** 小米 MiMo-TTS 语音合成配置、声音克隆与实时试听弹窗 */

import { useEffect, useId, useRef, useState } from 'react'
import { CheckCircle2, Eye, EyeOff, Play, Trash2, Upload, Volume2, X } from 'lucide-react'
import type { TtsConfigOverview, TtsPreviewResult } from '../types/merchFlowTypes'

interface TtsConfigDialogProps {
  open: boolean
  config: TtsConfigOverview | undefined
  saving: boolean
  previewing: boolean
  uploadingSample: boolean
  previewResult: TtsPreviewResult | null
  onClose: () => void
  onSave: (payload: {
    apiKey: string
    model: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voice: string
    voiceDesignPrompt: string
    optimizeTextPreview: boolean
    audioFormat: 'wav' | 'mp3'
  }) => void
  onClearKey: () => void
  onUploadSample: (file: File) => void
  onPreview: (payload: {
    text: string
    model: 'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
    voice: string
    voiceDesignPrompt: string
    optimizeTextPreview: boolean
    apiKey: string
  }) => void
  onResetPreview: () => void
}

const DEFAULT_PREVIEW_TEXT =
  '姐妹们看过来！这款迷你无线便携榨汁杯 40 秒就能喝上鲜果汁，今天限时只要三十九块九！'

export function TtsConfigDialog({
  open,
  config,
  saving,
  previewing,
  uploadingSample,
  previewResult,
  onClose,
  onSave,
  onClearKey,
  onUploadSample,
  onPreview,
  onResetPreview,
}: TtsConfigDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const sampleInputRef = useRef<HTMLInputElement>(null)
  const titleId = useId()

  const [apiKey, setApiKey] = useState('')
  const [showKey, setShowKey] = useState(false)
  const [model, setModel] = useState<
    'mimo-v2.5-tts' | 'mimo-v2.5-tts-voicedesign' | 'mimo-v2.5-tts-voiceclone'
  >('mimo-v2.5-tts')
  const [voice, setVoice] = useState('冰糖')
  const [designPrompt, setDesignPrompt] = useState(
    '热情有感染力的年轻女性电商带货主播，语速轻快、情绪饱满、咬字清晰',
  )
  const [optimizePreview, setOptimizePreview] = useState(false)
  const [audioFormat, setAudioFormat] = useState<'wav' | 'mp3'>('wav')
  const [previewText, setPreviewText] = useState(DEFAULT_PREVIEW_TEXT)

  useEffect(() => {
    if (open && config) {
      setModel(config.model)
      setVoice(config.voice || '冰糖')
      setDesignPrompt(config.voiceDesignPrompt)
      setOptimizePreview(config.optimizeTextPreview)
      setAudioFormat(config.audioFormat)
      setApiKey('')
      onResetPreview()
    }
  }, [open, config])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  // Safari 外部点击关闭兼容兜底
  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return

    let pressedOutside = false
    const isOutside = (e: PointerEvent) => {
      const rect = dialog.getBoundingClientRect()
      return (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      )
    }
    const onDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e)
    }
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) dialog.close()
    }
    dialog.addEventListener('pointerdown', onDown)
    dialog.addEventListener('pointerup', onUp)
    return () => {
      dialog.removeEventListener('pointerdown', onDown)
      dialog.removeEventListener('pointerup', onUp)
    }
  }, [])

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    onSave({
      apiKey: apiKey.trim(),
      model,
      voice,
      voiceDesignPrompt: designPrompt.trim(),
      optimizeTextPreview: optimizePreview,
      audioFormat,
    })
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="merchDialog"
      style={{ width: 'min(720px, calc(100vw - 2rem))' }}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = ''
        onClose()
      }}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="flex items-center justify-between border-b border-[#e4e4df] px-6 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fff4ed] text-[#ea580c]">
            <Volume2 className="h-4 w-4" />
          </span>
          <div>
            <h1 id={titleId} className="text-base font-semibold text-[#141413]">
              小米 MiMo-TTS 语音合成配置（OpenAI 兼容接口）
            </h1>
            <p className="text-xs text-[#62625d]">
              支持预置高质量人声、自然语言音色设计（voicedesign）与声音克隆（voiceclone）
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
      </div>

      <form onSubmit={handleSubmit} className="space-y-4 overflow-y-auto px-6 py-5">
        {/* API Key 区域 */}
        <div className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5">
          <div className="mb-1.5 flex items-center justify-between">
            <label htmlFor="mimo-apikey" className="text-xs font-semibold text-[#141413]">
              1. 小米 MiMo API Key（端点已内置：api.xiaomimimo.com）
            </label>
            {config?.hasApiKey && (
              <span className="inline-flex items-center gap-1 rounded-full bg-[#dcfce7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#15803d]">
                <CheckCircle2 className="h-3 w-3" />
                已接入 {config.maskedApiKey}
              </span>
            )}
          </div>
          <div className="relative">
            <input
              id="mimo-apikey"
              type={showKey ? 'text' : 'password'}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={
                config?.hasApiKey
                  ? `已保存 ${config.maskedApiKey}（留空沿用当前密钥）`
                  : '粘贴 sk-xxxx 小米 MiMo API Key'
              }
              className="merchFieldInput pr-10 font-mono text-xs"
            />
            <button
              type="button"
              aria-label={showKey ? '隐藏密钥' : '显示密钥'}
              onClick={() => setShowKey((prev) => !prev)}
              className="absolute top-1/2 right-2.5 -translate-y-1/2 text-[#62625d] hover:text-[#141413]"
            >
              {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {/* 模型选择 */}
        <div>
          <div className="mb-2 text-xs font-semibold text-[#141413]">2. 选择 MiMo-TTS 模型模式</div>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            {(config?.mimoModels ?? []).map((item) => {
              const active = item.id === model
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setModel(item.id)}
                  className={`rounded-xl border p-3 text-left transition ${
                    active
                      ? 'border-[#ea580c] bg-[#fff4ed]'
                      : 'border-[#e4e4df] bg-white hover:bg-[#fafaf8]'
                  }`}
                >
                  <div className="font-mono text-[11px] font-semibold text-[#ea580c]">{item.id}</div>
                  <div className="mt-1 text-xs font-semibold text-[#141413]">
                    {item.name.split(' (')[0]}
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[#62625d]">
                    {item.description}
                  </p>
                </button>
              )
            })}
          </div>
        </div>

        {/* 根据模型动态展示对应参数 */}
        {model === 'mimo-v2.5-tts' && (
          <div>
            <div className="mb-2 text-xs font-semibold text-[#141413]">3. 选择官方预置音色</div>
            <div className="grid grid-cols-3 gap-2">
              {(config?.mimoVoices ?? []).map((v) => (
                <button
                  key={v.id}
                  type="button"
                  onClick={() => setVoice(v.id)}
                  className={`rounded-lg border px-2.5 py-2 text-left text-xs transition ${
                    voice === v.id
                      ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#c2410c]'
                      : 'border-[#e4e4df] bg-white text-[#141413] hover:bg-[#fafaf8]'
                  }`}
                >
                  <div>{v.id}</div>
                  <div className="text-[10px] font-normal text-[#62625d]">{v.style}</div>
                </button>
              ))}
            </div>
          </div>
        )}

        {model === 'mimo-v2.5-tts-voicedesign' && (
          <div className="space-y-2.5 rounded-xl border border-[#fed7aa] bg-[#fffaf5] p-3.5">
            <label htmlFor="mimo-design" className="block text-xs font-semibold text-[#141413]">
              3. 音色设计描述（发给 user 消息，定制专属带货主播人设声音）
            </label>
            <textarea
              id="mimo-design"
              rows={2}
              required
              value={designPrompt}
              onChange={(e) => setDesignPrompt(e.target.value)}
              className="merchFieldInput text-xs"
            />
            <label className="flex items-center gap-2 text-xs text-[#141413]">
              <input
                type="checkbox"
                checked={optimizePreview}
                onChange={(e) => setOptimizePreview(e.target.checked)}
                className="accent-[#ea580c]"
              />
              <span>开启 optimize_text_preview（智能润色优化音频播报文本）</span>
            </label>
          </div>
        )}

        {model === 'mimo-v2.5-tts-voiceclone' && (
          <div className="rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-semibold text-[#141413]">3. 上传人声样本（仅支持 MP3 / WAV）</div>
                <p className="mt-0.5 text-[#62625d]">
                  {config?.hasVoiceCloneSample
                    ? `当前已上传样本：${config.voiceCloneSampleName}`
                    : '尚未上传声音克隆样本，请上传 5~15 秒清晰人声录音。'}
                </p>
              </div>
              <input
                ref={sampleInputRef}
                type="file"
                accept=".mp3,.wav,audio/mpeg,audio/wav"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) {
                    onUploadSample(f)
                    e.target.value = ''
                  }
                }}
              />
              <button
                type="button"
                disabled={uploadingSample}
                onClick={() => sampleInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3 py-1.5 font-semibold text-white hover:bg-[#2d2d2b]"
              >
                <Upload className="h-3.5 w-3.5" />
                {uploadingSample ? '上传中...' : '上传 MP3 / WAV 样本'}
              </button>
            </div>
          </div>
        )}

        {/* 实时试听区 */}
        <div className="space-y-2.5 rounded-xl border border-[#e4e4df] bg-white p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-[#141413]">实时合成试听</span>
            <select
              aria-label="输出格式"
              value={audioFormat}
              onChange={(e) => setAudioFormat(e.target.value as 'wav' | 'mp3')}
              className="rounded border border-[#e4e4df] bg-[#fafaf8] px-2 py-0.5 font-mono text-[11px]"
            >
              <option value="wav">WAV 无损</option>
              <option value="mp3">MP3 轻量</option>
            </select>
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              value={previewText}
              onChange={(e) => setPreviewText(e.target.value)}
              className="merchFieldInput text-xs"
            />
            <button
              type="button"
              disabled={previewing || (!apiKey.trim() && !config?.hasApiKey)}
              onClick={() =>
                onPreview({
                  text: previewText,
                  model,
                  voice,
                  voiceDesignPrompt: designPrompt,
                  optimizeTextPreview: optimizePreview,
                  apiKey: apiKey.trim(),
                })
              }
              className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-[#ea580c] bg-[#fff4ed] px-3.5 py-2 text-xs font-semibold text-[#c2410c] hover:bg-[#ffedd5] disabled:opacity-50"
            >
              <Play className="h-3.5 w-3.5" />
              {previewing ? '合成中...' : '试听'}
            </button>
          </div>

          {previewResult && (
            <div
              className={`rounded-lg border p-2.5 text-xs ${
                previewResult.ok
                  ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                  : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
              }`}
            >
              <div className="font-medium">{previewResult.message}</div>
              {previewResult.finalTextPreview && (
                <div className="mt-1 text-[11px] text-[#141413]">
                  智能润色文本：{previewResult.finalTextPreview}
                </div>
              )}
              {previewResult.audioUrl && (
                <audio controls autoPlay src={previewResult.audioUrl} className="mt-2 h-9 w-full" />
              )}
            </div>
          )}
        </div>

        {/* 底部操作按钮 */}
        <div className="flex items-center justify-between border-t border-[#e4e4df] pt-3">
          {config?.hasApiKey ? (
            <button
              type="button"
              onClick={onClearKey}
              className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] px-3 py-1.5 text-xs font-medium text-[#b91c1c] hover:bg-[#fef2f2]"
            >
              <Trash2 className="h-3.5 w-3.5" />
              清除 MiMo Key
            </button>
          ) : (
            <span />
          )}

          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              className="rounded-lg border border-[#e4e4df] px-4 py-2 text-xs text-[#62625d] hover:bg-[#efefeb]"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white hover:bg-[#c2410c] disabled:opacity-50"
            >
              {saving ? '保存中...' : '保存语音配置'}
            </button>
          </div>
        </div>
      </form>
    </dialog>
  )
}
