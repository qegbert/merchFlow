/** V2 页面 02：账号矩阵与人设资产（每个带货号独立绑定人设、任意语音厂商音色、V2 无遮挡版式与错峰时段） */

import { useId, useRef, useState } from 'react'
import { Camera, Clock, Edit3, Plus, Power, Trash2, Users, Volume2, X } from 'lucide-react'
import type {
  AccountProfileItem,
  AccountSavePayload,
  TtsHubOverview,
  V2TemplateMeta,
} from '../types/v2Types'

interface AccountMatrixViewProps {
  accounts: AccountProfileItem[]
  ttsOverview: TtsHubOverview | undefined
  templates: V2TemplateMeta[]
  saving: boolean
  onCreateAccount: (payload: AccountSavePayload) => void
  onUpdateAccount: (accountId: string, payload: AccountSavePayload) => void
  onToggleAccount: (accountId: string) => void
  onDeleteAccount: (accountId: string) => void
  onUploadAvatar: (accountId: string, file: File) => void
  onOpenTtsHub: () => void
}

export function AccountMatrixView({
  accounts,
  ttsOverview,
  templates,
  saving,
  onCreateAccount,
  onUpdateAccount,
  onToggleAccount,
  onDeleteAccount,
  onUploadAvatar,
  onOpenTtsHub,
}: AccountMatrixViewProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const avatarInputRef = useRef<HTMLInputElement>(null)
  const [avatarTargetAccId, setAvatarTargetAccId] = useState<string>('')
  const titleId = useId()
  const ttsProviders = ttsOverview?.providers ?? []

  const [editingId, setEditingId] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [niche, setNiche] = useState('居家百货')
  const [personaPrompt, setPersonaPrompt] = useState('')
  const [ttsProviderId, setTtsProviderId] = useState('mimo')
  const [ttsModel, setTtsModel] = useState('mimo-v2.5-tts')
  const [ttsVoice, setTtsVoice] = useState('冰糖')
  const [ttsDesignPrompt, setTtsDesignPrompt] = useState('')
  const [defaultTemplate, setDefaultTemplate] = useState<
    'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2'
  >('hookTopBarV2')
  const [dailyTarget, setDailyTarget] = useState(3)
  const [timeSlotsText, setTimeSlotsText] = useState('11:30, 18:00, 21:00')
  const [cooldownHours, setCooldownHours] = useState(24)

  const selectedProvider =
    ttsProviders.find((p) => p.providerId === ttsProviderId) ?? ttsProviders[0]

  const openCreateModal = () => {
    setEditingId(null)
    setName('')
    setNiche('居家百货 / 好物推荐')
    setPersonaPrompt('真实自用分享口吻，前3秒强反差留人，讲清具体使用场景和高性价比卖点。')
    const defProv = ttsProviders.find((p) => p.isActive) ?? ttsProviders[0]
    setTtsProviderId(defProv?.providerId ?? 'mimo')
    setTtsModel(defProv?.configuredModel ?? 'mimo-v2.5-tts')
    setTtsVoice(defProv?.configuredVoice ?? '冰糖')
    setTtsDesignPrompt(defProv?.voiceDesignPrompt ?? '')
    setDefaultTemplate('hookTopBarV2')
    setDailyTarget(3)
    setTimeSlotsText('11:30, 18:00, 21:00')
    setCooldownHours(24)
    dialogRef.current?.showModal()
  }

  const openEditModal = (acc: AccountProfileItem) => {
    setEditingId(acc.id)
    setName(acc.name)
    setNiche(acc.niche)
    setPersonaPrompt(acc.personaPrompt)
    setTtsProviderId(acc.ttsProviderId)
    setTtsModel(acc.ttsModel)
    setTtsVoice(acc.ttsVoice)
    setTtsDesignPrompt(acc.ttsDesignPrompt)
    setDefaultTemplate(acc.defaultTemplate)
    setDailyTarget(acc.dailyTarget)
    setTimeSlotsText((acc.timeSlots || []).join(', '))
    setCooldownHours(acc.cooldownHours)
    dialogRef.current?.showModal()
  }

  const handleProviderChange = (nextId: string) => {
    setTtsProviderId(nextId)
    const found = ttsProviders.find((p) => p.providerId === nextId)
    if (found) {
      setTtsModel(found.configuredModel || found.defaultModel)
      setTtsVoice(found.configuredVoice || found.defaultVoice)
      setTtsDesignPrompt(found.voiceDesignPrompt || '')
    }
  }

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const payload: AccountSavePayload = {
      name: name.trim(),
      niche: niche.trim() || '居家百货',
      personaPrompt: personaPrompt.trim(),
      ttsProviderId,
      ttsModel,
      ttsVoice,
      ttsDesignPrompt: ttsDesignPrompt.trim(),
      defaultTemplate,
      dailyTarget,
      timeSlots: timeSlotsText
        .split(/[,，\s]+/)
        .map((s) => s.trim())
        .filter(Boolean),
      cooldownHours,
    }
    if (editingId) onUpdateAccount(editingId, payload)
    else onCreateAccount(payload)
    dialogRef.current?.close()
  }

  const tplNameMap = Object.fromEntries(templates.map((t) => [t.id, t.name]))

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#e4e4de] bg-white px-4 py-2.5">
        <div className="flex items-center gap-2 text-xs text-[#62625d]">
          <Users className="h-3.5 w-3.5 text-[#ea580c]" />
          <span>
            共 <strong className="numTabular text-[#141413]">{accounts.length}</strong> 个矩阵号（已启用{' '}
            <strong className="numTabular text-[#15803d]">
              {accounts.filter((a) => a.enabled === 1).length}
            </strong>{' '}
            个）· 每个账号独立绑定人设、语音厂商音色与错峰时段
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onOpenTtsHub}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4de] bg-[#fafaf8] px-3 py-1.5 text-xs font-semibold text-[#141413] hover:bg-[#efefeb]"
          >
            <Volume2 className="h-3.5 w-3.5 text-[#ea580c]" />
            管理语音厂商
          </button>
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#ea580c] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c]"
          >
            <Plus className="h-3.5 w-3.5" />
            新建带货账号
          </button>
        </div>
      </div>

      {/* 隐藏主播形象图上传控件 */}
      <input
        ref={avatarInputRef}
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="hidden"
        onChange={(e) => {
          const f = e.target.files?.[0]
          if (f && avatarTargetAccId) {
            onUploadAvatar(avatarTargetAccId, f)
            e.target.value = ''
          }
        }}
      />

      {/* 账号卡片矩阵 */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {accounts.map((acc) => {
          const prov = ttsProviders.find((p) => p.providerId === acc.ttsProviderId)
          return (
            <article
              key={acc.id}
              className={`rounded-2xl border bg-white p-5 transition ${
                acc.enabled === 1 ? 'border-[#e4e4df]' : 'border-dashed border-[#d4d4d8] opacity-65'
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex min-w-0 items-start gap-3">
                  <button
                    type="button"
                    onClick={() => {
                      setAvatarTargetAccId(acc.id)
                      avatarInputRef.current?.click()
                    }}
                    title="点击上传/更换该账号专属主播参考形象图（供视频换人与对口型复刻）"
                    className="group relative flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#e4e4de] bg-[#fafaf8]"
                  >
                    {acc.avatarUrl ? (
                      <img
                        src={acc.avatarUrl}
                        alt={acc.name}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <Camera className="h-4 w-4 text-[#85857e] group-hover:text-[#ea580c]" />
                    )}
                    <span className="absolute inset-x-0 bottom-0 bg-black/60 py-0.5 text-center text-[9px] text-white opacity-0 transition group-hover:opacity-100">
                      换形象
                    </span>
                  </button>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="text-base font-bold text-[#141413]">{acc.name}</h3>
                      <span className="rounded-full bg-[#fafaf8] px-2 py-0.5 text-[11px] font-medium text-[#62625d] border border-[#e4e4df]">
                        {acc.niche}
                      </span>
                      {acc.avatarUrl ? (
                        <span className="rounded-full bg-[#f0fdf4] px-2 py-0.5 text-[10px] font-semibold text-[#15803d]">
                          已绑主播形象
                        </span>
                      ) : (
                        <button
                          type="button"
                          onClick={() => {
                            setAvatarTargetAccId(acc.id)
                            avatarInputRef.current?.click()
                          }}
                          className="rounded-full border border-dashed border-[#ea580c] px-2 py-0.5 text-[10px] font-semibold text-[#c2410c] hover:bg-[#fff4ed]"
                        >
                          + 传主播形象图
                        </button>
                      )}
                    </div>
                    <p className="mt-1.5 text-xs leading-relaxed text-[#62625d]">
                      人设口吻：{acc.personaPrompt}
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    onClick={() => openEditModal(acc)}
                    aria-label={`编辑 ${acc.name}`}
                    className="rounded-lg border border-[#e4e4df] p-1.5 text-[#62625d] hover:bg-[#efefeb] hover:text-[#141413]"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onToggleAccount(acc.id)}
                    title={acc.enabled === 1 ? '暂停该账号' : '启用该账号'}
                    className="rounded-lg border border-[#e4e4df] p-1.5 text-[#62625d] hover:bg-[#efefeb]"
                  >
                    <Power className={`h-3.5 w-3.5 ${acc.enabled === 1 ? 'text-[#15803d]' : 'text-[#a1a1aa]'}`} />
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteAccount(acc.id)}
                    aria-label={`删除 ${acc.name}`}
                    className="rounded-lg border border-[#e4e4df] p-1.5 text-[#a1a1aa] hover:bg-[#fef2f2] hover:text-[#b91c1c]"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-2 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3 text-xs sm:grid-cols-2">
                <div>
                  <span className="text-[11px] text-[#62625d]">绑定语音引擎与音色</span>
                  <div className="mt-0.5 font-semibold text-[#141413]">
                    {prov ? prov.displayName.split('（')[0] : acc.ttsProviderId} ·{' '}
                    <span className="text-[#ea580c]">{acc.ttsVoice}</span>
                  </div>
                  <div className="font-mono text-[10px] text-[#62625d]">{acc.ttsModel}</div>
                </div>

                <div>
                  <span className="text-[11px] text-[#62625d]">默认成片版式（全屏无遮挡）</span>
                  <div className="mt-0.5 font-semibold text-[#141413]">
                    {tplNameMap[acc.defaultTemplate] ?? acc.defaultTemplate}
                  </div>
                  <div className="text-[10px] text-[#62625d]">
                    同品冷却防撞车：{acc.cooldownHours} 小时
                  </div>
                </div>
              </div>

              <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-1.5 text-[#62625d]">
                  <Clock className="h-3.5 w-3.5 text-[#ea580c]" />
                  <span>错峰黄金槽位：</span>
                  {(acc.timeSlots || []).map((slot) => (
                    <span
                      key={slot}
                      className="numTabular rounded bg-[#efefeb] px-1.5 py-0.5 font-mono text-[11px] font-semibold text-[#141413]"
                    >
                      {slot}
                    </span>
                  ))}
                </div>
                <span className="numTabular font-semibold text-[#141413]">
                  目标 {acc.dailyTarget} 条 / 天
                </span>
              </div>
            </article>
          )
        })}
      </div>

      {/* 新建 / 编辑账号原生 <dialog> */}
      <dialog
        ref={dialogRef}
        aria-labelledby={titleId}
        className="merchDialog"
        style={{ width: 'min(680px, calc(100vw - 2rem))' }}
        {...({ closedby: 'any' } as Record<string, string>)}
      >
        <div className="flex items-center justify-between border-b border-[#e4e4df] px-6 py-4">
          <h1 id={titleId} className="text-base font-semibold text-[#141413]">
            {editingId ? '编辑带货账号配置' : '新建带货矩阵账号'}
          </h1>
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
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor="acc-name" className="mb-1 block text-xs font-semibold text-[#141413]">
                账号名称
              </label>
              <input
                id="acc-name"
                type="text"
                required
                minLength={2}
                autoFocus
                placeholder="例如：宝妈居家省钱号"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="merchFieldInput text-xs"
              />
              <div className="merchFieldError">请输入至少 2 个字符的账号名称。</div>
            </div>

            <div>
              <label htmlFor="acc-niche" className="mb-1 block text-xs font-semibold text-[#141413]">
                垂类定位
              </label>
              <input
                id="acc-niche"
                type="text"
                required
                value={niche}
                onChange={(e) => setNiche(e.target.value)}
                className="merchFieldInput text-xs"
              />
            </div>
          </div>

          <div>
            <label htmlFor="acc-persona" className="mb-1 block text-xs font-semibold text-[#141413]">
              专属人设口吻 Prompt（自动注入该账号全部口播脚本生成）
            </label>
            <textarea
              id="acc-persona"
              rows={3}
              required
              minLength={4}
              value={personaPrompt}
              onChange={(e) => setPersonaPrompt(e.target.value)}
              className="merchFieldInput text-xs"
            />
          </div>

          {/* 自由绑定任意语音厂商与音色 */}
          <div className="space-y-3 rounded-xl border border-[#e4e4df] bg-[#fafaf8] p-3.5">
            <div className="text-xs font-semibold text-[#141413]">
              绑定专属语音模型（支持任意已配置的 TTS 厂商）
            </div>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
              <div>
                <label className="mb-1 block text-[11px] text-[#62625d]">语音厂商</label>
                <select
                  value={ttsProviderId}
                  onChange={(e) => handleProviderChange(e.target.value)}
                  className="merchFieldInput text-xs"
                >
                  {ttsProviders.map((p) => (
                    <option key={p.providerId} value={p.providerId}>
                      {p.displayName} {p.hasApiKey ? '✓' : '(未填Key)'}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-[#62625d]">语音模型</label>
                <select
                  value={ttsModel}
                  onChange={(e) => setTtsModel(e.target.value)}
                  className="merchFieldInput font-mono text-xs"
                >
                  {(selectedProvider?.models ?? []).map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label className="mb-1 block text-[11px] text-[#62625d]">音色 ID</label>
                <select
                  value={ttsVoice}
                  onChange={(e) => setTtsVoice(e.target.value)}
                  className="merchFieldInput text-xs"
                >
                  {(selectedProvider?.voices ?? []).map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {ttsModel === 'mimo-v2.5-tts-voicedesign' && (
              <div>
                <label className="mb-1 block text-[11px] text-[#62625d]">
                  账号专属音色设计描述（voicedesign）
                </label>
                <input
                  type="text"
                  value={ttsDesignPrompt}
                  onChange={(e) => setTtsDesignPrompt(e.target.value)}
                  placeholder="例如：温柔亲切的宝妈口吻，语速自然"
                  className="merchFieldInput text-xs"
                />
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#62625d]">默认 V2 版式</label>
              <select
                value={defaultTemplate}
                onChange={(e) =>
                  setDefaultTemplate(
                    e.target.value as 'hookTopBarV2' | 'cleanFullScreenV2' | 'beforeAfterSplitV2',
                  )
                }
                className="merchFieldInput text-xs"
              >
                {templates.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#62625d]">每日目标条数</label>
              <input
                type="number"
                min={1}
                max={20}
                value={dailyTarget}
                onChange={(e) => setDailyTarget(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#62625d]">同品冷却（小时）</label>
              <input
                type="number"
                min={0}
                max={168}
                value={cooldownHours}
                onChange={(e) => setCooldownHours(Number(e.target.value))}
                className="merchFieldInput numTabular text-xs"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-[#62625d]">
              错峰黄金发布时段（逗号分隔，如 11:30, 18:00, 21:00）
            </label>
            <input
              type="text"
              required
              value={timeSlotsText}
              onChange={(e) => setTimeSlotsText(e.target.value)}
              className="merchFieldInput font-mono text-xs"
            />
          </div>

          <div className="flex justify-end gap-2 border-t border-[#e4e4df] pt-4">
            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              className="rounded-lg border border-[#e4e4df] px-4 py-2 text-xs text-[#62625d]"
            >
              取消
            </button>
            <button
              type="submit"
              disabled={saving}
              className="rounded-lg bg-[#ea580c] px-5 py-2 text-xs font-semibold text-white hover:bg-[#c2410c]"
            >
              {saving ? '保存中...' : '保存账号配置'}
            </button>
          </div>
        </form>
      </dialog>
    </div>
  )
}
