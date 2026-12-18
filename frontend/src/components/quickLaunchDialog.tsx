/** 一键启动带货流水线弹窗（基于原生 <dialog> + showModal() + Safari 外部点击兼容兜底） */

import { useEffect, useId, useRef, useState } from 'react'
import { Rocket, X } from 'lucide-react'
import type { ProductItem, RenderTemplateMeta } from '../types/merchFlowTypes'

interface QuickLaunchDialogProps {
  open: boolean
  products: ProductItem[]
  templates: RenderTemplateMeta[]
  submitting: boolean
  onClose: () => void
  onSubmit: (payload: {
    productId: string
    referenceTranscript: string
    scriptCount: number
    templateId: 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
    autoRender: boolean
  }) => void
}

const DEFAULT_TRANSCRIPT =
  '别再花几百块买占地方的大机器了！每次用完清洗都要折腾半小时。看看这款巴掌大的便携好物，单手就能操作，40秒搞定，关键今天一杯奶茶钱直接带走，点下方链接趁库存还在赶紧冲！'

export function QuickLaunchDialog({
  open,
  products,
  templates,
  submitting,
  onClose,
  onSubmit,
}: QuickLaunchDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()
  const transcriptErrorId = useId()

  const [productId, setProductId] = useState('')
  const [templateId, setTemplateId] = useState<
    'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1'
  >('commerceHighlightV1')
  const [scriptCount, setScriptCount] = useState(2)
  const [referenceTranscript, setReferenceTranscript] = useState(DEFAULT_TRANSCRIPT)
  const [autoRender, setAutoRender] = useState(true)

  useEffect(() => {
    if (!productId && products.length > 0) {
      setProductId(products[0].id)
    }
  }, [products, productId])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) return
    if (open && !dialog.open) {
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  // Safari 不支持 closedby="any" 时，用按压+释放均在弹窗外坐标的精准轻触关闭兜底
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
    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e)
    }
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close()
      }
    }
    dialog.addEventListener('pointerdown', onPointerDown)
    dialog.addEventListener('pointerup', onPointerUp)
    return () => {
      dialog.removeEventListener('pointerdown', onPointerDown)
      dialog.removeEventListener('pointerup', onPointerUp)
    }
  }, [])

  const handleClose = () => {
    const dialog = dialogRef.current
    if (dialog) {
      dialog.returnValue = ''
    }
    onClose()
  }

  const handleSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (!productId) return
    onSubmit({
      productId,
      referenceTranscript,
      scriptCount,
      templateId,
      autoRender,
    })
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      className="merchDialog"
      onClose={handleClose}
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="flex items-center justify-between border-b border-[#e4e4df] px-6 py-4">
        <div className="flex items-center gap-2.5">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#fff4ed] text-[#ea580c]">
            <Rocket className="h-4 w-4" />
          </span>
          <div>
            <h1 id={titleId} className="text-base font-semibold text-[#141413]">
              一键启动带货生产流水线
            </h1>
            <p className="text-xs text-[#62625d]">
              自动串联「参考拆解 → 批量脚本裂变 → 纯 FFmpeg 并发出片」
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => dialogRef.current?.close()}
          aria-label="关闭弹窗"
          className="rounded-lg p-1.5 text-[#62625d] transition hover:bg-[#efefeb] hover:text-[#141413]"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <form onSubmit={handleSubmit} className="space-y-4 overflow-y-auto px-6 py-5">
        <div>
          <label htmlFor="ql-product" className="mb-1.5 block text-sm font-medium text-[#141413]">
            1. 选择目标带货商品
          </label>
          <select
            id="ql-product"
            required
            autoFocus
            value={productId}
            onChange={(e) => setProductId(e.target.value)}
            className="merchFieldInput"
          >
            {products.map((item) => (
              <option key={item.id} value={item.id}>
                [{item.aiScore}分] {item.title}（¥{item.price} · 佣金 {item.commissionRate}%）
              </option>
            ))}
          </select>
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor="ql-template" className="mb-1.5 block text-sm font-medium text-[#141413]">
              2. 选择 FFmpeg 视觉模板
            </label>
            <select
              id="ql-template"
              value={templateId}
              onChange={(e) =>
                setTemplateId(
                  e.target.value as 'commerceHighlightV1' | 'comparisonSplitV1' | 'minimalReviewV1',
                )
              }
              className="merchFieldInput"
            >
              {(templates.length > 0
                ? templates
                : [
                    { id: 'commerceHighlightV1', name: '爆款大字卡点模板' },
                    { id: 'comparisonSplitV1', name: '硬核实测对比模板' },
                    { id: 'minimalReviewV1', name: '极简好物种草模板' },
                  ]
              ).map((tpl) => (
                <option key={tpl.id} value={tpl.id}>
                  {tpl.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="ql-count" className="mb-1.5 block text-sm font-medium text-[#141413]">
              3. 裂变并渲染条数（1-6 条）
            </label>
            <input
              id="ql-count"
              type="number"
              min={1}
              max={6}
              required
              value={scriptCount}
              onChange={(e) => setScriptCount(Number(e.target.value))}
              className="merchFieldInput numTabular"
            />
            <div className="merchFieldError">请输入 1 到 6 之间的整数条数。</div>
          </div>
        </div>

        <div>
          <label htmlFor="ql-transcript" className="mb-1 block text-sm font-medium text-[#141413]">
            4. 参考爆款口播结构文本
          </label>
          <p className="mb-1.5 text-xs text-[#62625d]">
            至少输入 10 个字符，引擎会自动提取黄金钩子、痛点与 CTA 结构。
          </p>
          <textarea
            id="ql-transcript"
            rows={4}
            required
            minLength={10}
            value={referenceTranscript}
            onChange={(e) => setReferenceTranscript(e.target.value)}
            data-error={transcriptErrorId}
            className="merchFieldInput resize-y"
          />
          <div id={transcriptErrorId} className="merchFieldError">
            请输入至少 10 个字的参考爆款口播文本。
          </div>
        </div>

        <label className="flex items-center gap-2.5 rounded-xl border border-[#e4e4df] bg-[#fafaf8] px-3.5 py-2.5 text-sm text-[#141413]">
          <input
            type="checkbox"
            checked={autoRender}
            onChange={(e) => setAutoRender(e.target.checked)}
            className="h-4 w-4 accent-[#ea580c]"
          />
          <span>脚本生成后立即提交纯 FFmpeg 并发队列渲染 MP4 成片</span>
        </label>

        <div className="flex items-center justify-end gap-2.5 border-t border-[#e4e4df] pt-4">
          <button
            type="button"
            onClick={() => dialogRef.current?.close()}
            className="rounded-lg border border-[#e4e4df] bg-white px-4 py-2 text-sm font-medium text-[#62625d] transition hover:bg-[#efefeb]"
          >
            取消
          </button>
          <button
            type="submit"
            disabled={submitting || !productId}
            className="inline-flex items-center gap-2 rounded-lg bg-[#ea580c] px-5 py-2 text-sm font-medium text-white transition hover:bg-[#c2410c] disabled:opacity-50"
          >
            <Rocket className="h-4 w-4" />
            {submitting ? '正在编排并启动...' : '立即启动流水线'}
          </button>
        </div>
      </form>
    </dialog>
  )
}
