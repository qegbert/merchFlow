/** 主流大模型一键接入配置弹窗（只需选厂商并填写 API Key 即可即时生效） */

import { useEffect, useId, useRef, useState } from 'react'
import { CheckCircle2, ChevronDown, Eye, EyeOff, KeyRound, PlugZap, Trash2, X } from 'lucide-react'
import type { LlmProvidersOverview, LlmTestResult } from '../types/merchFlowTypes'

interface LlmConfigDialogProps {
  open: boolean
  overview: LlmProvidersOverview | undefined
  saving: boolean
  testing: boolean
  testResult: LlmTestResult | null
  onClose: () => void
  onSave: (payload: {
    providerId: string
    apiKey: string
    model?: string
    apiBase?: string
    activate: boolean
  }) => void
  onActivate: (providerId: string) => void
  onClear: (providerId: string) => void
  onTest: (payload: {
    providerId: string
    apiKey: string
    model?: string
    apiBase?: string
  }) => void
  onResetTestResult: () => void
}

export function LlmConfigDialog({
  open,
  overview,
  saving,
  testing,
  testResult,
  onClose,
  onSave,
  onActivate,
  onClear,
  onTest,
  onResetTestResult,
}: LlmConfigDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  const providers = overview?.providers ?? []
  const [selectedId, setSelectedId] = useState('deepseek')
  const [apiKey, setApiKey] = useState('')
  const [showKey, setShowKey] = useState(false)
  const [model, setModel] = useState('')
  const [apiBase, setApiBase] = useState('')
  const [showAdvanced, setShowAdvanced] = useState(false)

  const currentPreset = providers.find((p) => p.providerId === selectedId) ?? providers[0]

  useEffect(() => {
    if (open && overview) {
      const initialId =
        overview.activeProviderId !== 'builtin' ? overview.activeProviderId : 'deepseek'
      setSelectedId(initialId)
      const preset = overview.providers.find((p) => p.providerId === initialId)
      if (preset) {
        setModel(preset.configuredModel || preset.defaultModel)
        setApiBase(preset.configuredBaseUrl || preset.defaultBaseUrl)
        setShowAdvanced(initialId === 'custom')
      }
      setApiKey('')
      onResetTestResult()
    }
  }, [open])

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

  const handleSelectProvider = (providerId: string) => {
    setSelectedId(providerId)
    setApiKey('')
    setShowKey(false)
    onResetTestResult()
    const target = providers.find((p) => p.providerId === providerId)
    if (target) {
      setModel(target.configuredModel || target.defaultModel)
      setApiBase(target.configuredBaseUrl || target.defaultBaseUrl)
      setShowAdvanced(providerId === 'custom')
    }
  }

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!currentPreset) return
    onSave({
      providerId: currentPreset.providerId,
      apiKey: apiKey.trim(),
      model: model.trim() || currentPreset.defaultModel,
      apiBase: showAdvanced && apiBase.trim() ? apiBase.trim() : undefined,
      activate: true,
    })
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="merchDialog"
      style={{ width: 'min(760px, calc(100vw - 2rem))' }}
      onClose={() => {
        if (dialogRef.current) dialogRef.current.returnValue = ''
        onClose()
      }}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      {/* 顶栏 */}
      <div className="flex items-center justify-between border-b border-[#e4e4df] px-6 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fff4ed] text-[#ea580c]">
            <KeyRound className="h-4 w-4" />
          </span>
          <div>
            <h1 id={titleId} className="text-base font-semibold text-[#141413]">
              主流大模型接入（只需填 API Key 即用）
            </h1>
            <p className="text-xs text-[#62625d]">
              当前生效：
              <strong className="text-[#141413]">
                {overview?.activeDisplayName ?? '内置本地引擎'}
              </strong>
              {overview?.usingExternalLlm && (
                <span className="ml-1.5 font-mono text-[#ea580c]">· {overview.activeModel}</span>
              )}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="关闭弹窗"
          className="rounded-lg p-1.5 text-[#62625d] hover:bg-[#efefeb] hover:text-[#141413]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* 主体：厂商卡片网格 + 极简 API Key 配置表单 */}
      <div className="space-y-5 overflow-y-auto px-6 py-5">
        <div>
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[#62625d]">
              1. 选择大模型厂商（已内置官方接口地址与推荐模型）
            </span>
            {overview?.usingExternalLlm && (
              <button
                type="button"
                onClick={() => onActivate('builtin')}
                className="text-xs font-medium text-[#62625d] underline hover:text-[#141413]"
              >
                切回内置免 Key 本地引擎
              </button>
            )}
          </div>

          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
            {providers.map((item) => {
              const selected = item.providerId === selectedId
              return (
                <button
                  key={item.providerId}
                  type="button"
                  onClick={() => handleSelectProvider(item.providerId)}
                  className={`relative rounded-xl border p-2.5 text-left transition ${
                    selected
                      ? 'border-[#ea580c] bg-[#fff4ed] ring-2 ring-[#ea580c]/15'
                      : 'border-[#e4e4df] bg-[#fafaf8] hover:bg-[#efefeb]'
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className="text-[10px] font-medium text-[#62625d]">{item.region}</span>
                    {item.isActive ? (
                      <span className="h-2 w-2 rounded-full bg-[#15803d]" title="当前生效" />
                    ) : item.hasApiKey ? (
                      <span className="h-2 w-2 rounded-full bg-[#ea580c]" title="已配置 Key" />
                    ) : null}
                  </div>
                  <div className="mt-1 truncate text-xs font-semibold text-[#141413]">
                    {item.displayName.split('（')[0]}
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[10px] text-[#62625d]">
                    {item.configuredModel}
                  </div>
                </button>
              )
            })}
          </div>
        </div>

        {currentPreset && (
          <form onSubmit={handleSubmit} className="space-y-4 rounded-2xl border border-[#e4e4df] bg-[#fafaf8] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="text-sm font-semibold text-[#141413]">
                  {currentPreset.displayName}
                </div>
                <p className="mt-0.5 text-xs text-[#62625d]">{currentPreset.docHint}</p>
              </div>
              {currentPreset.hasApiKey && (
                <span className="inline-flex items-center gap-1 rounded-full bg-[#dcfce7] px-2.5 py-0.5 font-mono text-[11px] font-semibold text-[#15803d]">
                  <CheckCircle2 className="h-3 w-3" />
                  已保存 {currentPreset.maskedApiKey}
                </span>
              )}
            </div>

            {/* 核心输入：API Key */}
            <div>
              <label htmlFor="llm-apikey" className="mb-1 block text-xs font-semibold text-[#141413]">
                2. 粘贴 API Key（{currentPreset.hasApiKey ? '留空则沿用已保存密钥' : '必填'}）
              </label>
              <div className="relative">
                <input
                  id="llm-apikey"
                  type={showKey ? 'text' : 'password'}
                  autoFocus
                  required={!currentPreset.hasApiKey}
                  placeholder={
                    currentPreset.hasApiKey
                      ? `已保存 ${currentPreset.maskedApiKey}（如需更换请粘贴新 Key）`
                      : currentPreset.keyPlaceholder
                  }
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  className="merchFieldInput pr-10 font-mono text-xs"
                />
                <button
                  type="button"
                  aria-label={showKey ? '隐藏 API Key' : '显示 API Key'}
                  onClick={() => setShowKey((prev) => !prev)}
                  className="absolute top-1/2 right-2.5 -translate-y-1/2 text-[#62625d] hover:text-[#141413]"
                >
                  {showKey ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {/* 推荐模型一键切换（无需手敲，但也支持手动输入如豆包 ep-xxxx） */}
            <div>
              <label htmlFor="llm-model" className="mb-1 block text-xs font-medium text-[#62625d]">
                模型选择（已预设默认模型，可点击切换或手填）
              </label>
              <div className="mb-2 flex flex-wrap gap-1.5">
                {currentPreset.models.map((m) => (
                  <button
                    key={m}
                    type="button"
                    onClick={() => setModel(m)}
                    className={`rounded-lg border px-2.5 py-1 font-mono text-[11px] transition ${
                      model === m
                        ? 'border-[#ea580c] bg-[#fff4ed] font-semibold text-[#ea580c]'
                        : 'border-[#e4e4df] bg-white text-[#62625d] hover:bg-[#efefeb]'
                    }`}
                  >
                    {m}
                  </button>
                ))}
              </div>
              <input
                id="llm-model"
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                className="merchFieldInput font-mono text-xs"
              />
            </div>

            {/* 高级 Base URL 折叠项 */}
            <div>
              <button
                type="button"
                onClick={() => setShowAdvanced((prev) => !prev)}
                className="inline-flex items-center gap-1 text-xs font-medium text-[#62625d] hover:text-[#141413]"
              >
                <ChevronDown
                  className={`h-3.5 w-3.5 transition-transform ${showAdvanced ? 'rotate-180' : ''}`}
                />
                高级设置：自定义接口地址 Base URL（主流官方一般无需修改）
              </button>
              {showAdvanced && (
                <div className="mt-2">
                  <input
                    type="url"
                    value={apiBase}
                    onChange={(e) => setApiBase(e.target.value)}
                    placeholder={currentPreset.defaultBaseUrl}
                    className="merchFieldInput font-mono text-xs"
                  />
                </div>
              )}
            </div>

            {/* 连通性测试结果反馈条 */}
            {testResult && (
              <div
                className={`rounded-xl border px-3 py-2 text-xs ${
                  testResult.ok
                    ? 'border-[#bbf7d0] bg-[#f0fdf4] text-[#15803d]'
                    : 'border-[#fecaca] bg-[#fef2f2] text-[#b91c1c]'
                }`}
              >
                <span className="font-semibold">
                  {testResult.ok ? `✓ 测试通过 (${testResult.latencyMs}ms)` : `× 测试失败 (${testResult.latencyMs}ms)`}
                </span>
                <span className="ml-2">{testResult.message}</span>
              </div>
            )}

            {/* 底部动作栏 */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#e4e4df] pt-3">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={testing || (!apiKey.trim() && !currentPreset.hasApiKey)}
                  onClick={() =>
                    onTest({
                      providerId: currentPreset.providerId,
                      apiKey: apiKey.trim(),
                      model: model.trim() || currentPreset.defaultModel,
                      apiBase: showAdvanced && apiBase.trim() ? apiBase.trim() : undefined,
                    })
                  }
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb] disabled:opacity-50"
                >
                  <PlugZap className="h-3.5 w-3.5 text-[#ea580c]" />
                  {testing ? '正在握手测试...' : '测试连通性'}
                </button>

                {currentPreset.hasApiKey && (
                  <button
                    type="button"
                    onClick={() => onClear(currentPreset.providerId)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#fecaca] bg-white px-2.5 py-1.5 text-xs font-medium text-[#b91c1c] hover:bg-[#fef2f2]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    清除 Key
                  </button>
                )}
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => dialogRef.current?.close()}
                  className="rounded-lg border border-[#e4e4df] bg-white px-4 py-2 text-xs font-medium text-[#62625d] hover:bg-[#efefeb]"
                >
                  关闭
                </button>
                <button
                  type="submit"
                  disabled={saving || (!apiKey.trim() && !currentPreset.hasApiKey)}
                  className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white transition hover:bg-[#c2410c] disabled:opacity-50"
                >
                  {saving ? '保存中...' : '保存并立即启用'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </dialog>
  )
}
