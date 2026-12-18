/** 选品中心视图：多因子权重调节、CSV 批量导入、新增商品与语义化响应式数据表格 */

import { useId, useRef, useState } from 'react'
import { ArrowRight, Download, Plus, SlidersHorizontal, Upload, X } from 'lucide-react'
import type { ProductCreatePayload, ProductItem, ScoringWeights } from '../types/merchFlowTypes'

interface ProductPoolViewProps {
  products: ProductItem[]
  loading: boolean
  onImportCsv: (file: File) => void
  onCreateProduct: (payload: ProductCreatePayload) => void
  onRecalculate: (weights: ScoringWeights) => void
  onSelectForViralLab: (product: ProductItem) => void
}

const SAMPLE_CSV = `商品名称,类目,售价,佣金率,店铺评分,退货率,供给分,有爆款素材,卖点
桌面迷你高速小风扇 100档调速,居家百货,35.9,38,4.91,3.2,94,是,冰感制冷风|续航12小时|静音不吵人
折叠双层沥水碗架 免安装款,厨房收纳,49.9,32,4.86,4.8,89,是,一秒展开免安装|加厚碳钢不生锈|可拆卸接水盘`

export function ProductPoolView({
  products,
  loading,
  onImportCsv,
  onCreateProduct,
  onRecalculate,
  onSelectForViralLab,
}: ProductPoolViewProps) {
  const captionId = useId()
  const addDialogRef = useRef<HTMLDialogElement>(null)
  const addTitleId = useId()
  const fileInputRef = useRef<HTMLInputElement>(null)

  const [categoryFilter, setCategoryFilter] = useState('全类目')
  const [minCommission, setMinCommission] = useState(0)
  const [onlyViral, setOnlyViral] = useState(false)
  const [showWeights, setShowWeights] = useState(false)
  const [weights, setWeights] = useState<ScoringWeights>({
    commissionWeight: 0.35,
    ratingWeight: 0.25,
    returnPenaltyWeight: 0.2,
    supplyWeight: 0.2,
  })

  // 新增商品表单状态
  const [formTitle, setFormTitle] = useState('')
  const [formCategory, setFormCategory] = useState('居家百货')
  const [formPrice, setFormPrice] = useState('29.9')
  const [formCommission, setFormCommission] = useState('35')
  const [formRating, setFormRating] = useState('4.88')
  const [formReturnRate, setFormReturnRate] = useState('4.0')
  const [formPoints, setFormPoints] = useState('高性价比爆款|轻巧易收纳|开箱即用')

  const categories = ['全类目', ...Array.from(new Set(products.map((p) => p.category)))]

  const filteredProducts = products.filter((item) => {
    if (categoryFilter !== '全类目' && item.category !== categoryFilter) return false
    if (item.commissionRate < minCommission) return false
    if (onlyViral && item.hasViralMaterial !== 1) return false
    return true
  })

  const handleDownloadSampleCsv = () => {
    const blob = new Blob(['\uFEFF' + SAMPLE_CSV], { type: 'text/csv;charset=utf-8;' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'merchFlow_products_sample.csv'
    link.click()
    URL.revokeObjectURL(url)
  }

  const handleCreateSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    onCreateProduct({
      title: formTitle.trim(),
      category: formCategory.trim() || '居家百货',
      price: Number(formPrice),
      commissionRate: Number(formCommission),
      shopRating: Number(formRating),
      returnRate: Number(formReturnRate),
      supplyScore: 90,
      hasViralMaterial: true,
      sellingPoints: formPoints
        .split(/[|；;]/)
        .map((s) => s.trim())
        .filter(Boolean),
    })
    setFormTitle('')
    addDialogRef.current?.close()
  }

  return (
    <div className="space-y-5">
      {/* 顶部工具栏 */}
      <div className="flex flex-col justify-between gap-3 rounded-2xl border border-[#e4e4df] bg-white p-4 md:flex-row md:items-center">
        <div className="flex flex-wrap items-center gap-2.5">
          <select
            aria-label="按类目筛选"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-3 py-1.5 text-sm text-[#141413]"
          >
            {categories.map((cat) => (
              <option key={cat} value={cat}>
                {cat}
              </option>
            ))}
          </select>

          <label className="flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-3 py-1.5 text-sm text-[#141413]">
            <span className="text-xs text-[#62625d]">佣金 ≥</span>
            <input
              type="number"
              min={0}
              max={80}
              value={minCommission}
              onChange={(e) => setMinCommission(Number(e.target.value))}
              className="numTabular w-12 bg-transparent text-right font-semibold outline-none"
            />
            <span className="text-xs text-[#62625d]">%</span>
          </label>

          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#e4e4df] bg-[#fafaf8] px-3 py-1.5 text-sm text-[#141413]">
            <input
              type="checkbox"
              checked={onlyViral}
              onChange={(e) => setOnlyViral(e.target.checked)}
              className="accent-[#ea580c]"
            />
            <span className="text-xs font-medium">仅看已有爆款素材</span>
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowWeights((prev) => !prev)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            多因子权重
          </button>

          <button
            type="button"
            onClick={handleDownloadSampleCsv}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs font-medium text-[#62625d] hover:bg-[#efefeb]"
          >
            <Download className="h-3.5 w-3.5" />
            CSV 模板
          </button>

          <input
            ref={fileInputRef}
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) {
                onImportCsv(file)
                e.target.value = ''
              }
            }}
          />
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#e4e4df] bg-white px-3 py-1.5 text-xs font-medium text-[#141413] hover:bg-[#efefeb]"
          >
            <Upload className="h-3.5 w-3.5" />
            导入 CSV
          </button>

          <button
            type="button"
            onClick={() => addDialogRef.current?.showModal()}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#141413] px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-[#2d2d2b]"
          >
            <Plus className="h-3.5 w-3.5" />
            新增商品
          </button>
        </div>
      </div>

      {/* 可折叠多因子打分权重面板 */}
      {showWeights && (
        <div className="rounded-2xl border border-[#fed7aa] bg-[#fffaf5] p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-[#141413]">多因子选品推荐分权重调节</h3>
              <p className="text-xs text-[#62625d]">
                调整佣金率、口碑评分、低退货安全度与供给稳定性的权重，一键重算全库推荐分。
              </p>
            </div>
            <button
              type="button"
              onClick={() => onRecalculate(weights)}
              className="rounded-lg bg-[#ea580c] px-4 py-1.5 text-xs font-semibold text-white hover:bg-[#c2410c]"
            >
              应用权重并重算
            </button>
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { key: 'commissionWeight' as const, label: '高佣金权重' },
              { key: 'ratingWeight' as const, label: '店铺评分权重' },
              { key: 'returnPenaltyWeight' as const, label: '低退货权重' },
              { key: 'supplyWeight' as const, label: '供给稳定权重' },
            ].map((item) => (
              <label key={item.key} className="block rounded-xl border border-[#e4e4df] bg-white p-3">
                <div className="flex justify-between text-xs font-medium text-[#141413]">
                  <span>{item.label}</span>
                  <span className="numTabular font-semibold text-[#ea580c]">
                    {Math.round(weights[item.key] * 100)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={1}
                  step={0.05}
                  value={weights[item.key]}
                  onChange={(e) =>
                    setWeights((prev) => ({ ...prev, [item.key]: Number(e.target.value) }))
                  }
                  className="mt-2 w-full accent-[#ea580c]"
                />
              </label>
            ))}
          </div>
        </div>
      )}

      {/* 语义化响应式商品池表格（严格应用 container-type + sticky + 窄屏折叠卡片） */}
      <div
        tabIndex={0}
        role="region"
        aria-labelledby={captionId}
        className="tableWrapper"
      >
        <table className="merchTable">
          <caption id={captionId}>
            高潜力选品池（当前筛选命中 {filteredProducts.length} 款，按 AI 多因子综合分倒序排列）
          </caption>
          <thead>
            <tr>
              <th scope="col">商品名称与核心卖点</th>
              <th scope="col">类目</th>
              <th scope="col">售价</th>
              <th scope="col">佣金率</th>
              <th scope="col">评分 / 退货</th>
              <th scope="col">综合推荐分</th>
              <th scope="col">操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} className="py-10 text-center text-sm text-[#62625d]">
                  正在加载商品池...
                </td>
              </tr>
            ) : filteredProducts.length === 0 ? (
              <tr>
                <td colSpan={7} className="py-10 text-center text-sm text-[#62625d]">
                  当前筛选条件下暂无商品，请放宽条件或导入 CSV 商品榜。
                </td>
              </tr>
            ) : (
              filteredProducts.map((item) => (
                <tr key={item.id}>
                  <th scope="row" className="min-w-[260px]">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-[#141413]">{item.title}</span>
                      {item.hasViralMaterial === 1 && (
                        <span className="shrink-0 rounded bg-[#fff4ed] px-1.5 py-0.5 text-[10px] font-semibold text-[#ea580c]">
                          有爆款参考
                        </span>
                      )}
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {item.sellingPoints.slice(0, 3).map((pt) => (
                        <span
                          key={pt}
                          className="rounded border border-[#e4e4df] bg-[#fafaf8] px-1.5 py-0.5 text-[11px] font-normal text-[#62625d]"
                        >
                          {pt}
                        </span>
                      ))}
                    </div>
                  </th>
                  <td data-label="类目" className="whitespace-nowrap text-[#62625d]">
                    {item.category}
                  </td>
                  <td data-label="售价" className="numTabular whitespace-nowrap font-semibold text-[#141413]">
                    ¥{item.price.toFixed(1)}
                  </td>
                  <td data-label="佣金率" className="numTabular whitespace-nowrap font-semibold text-[#ea580c]">
                    {item.commissionRate.toFixed(1)}%
                  </td>
                  <td data-label="评分 / 退货" className="numTabular whitespace-nowrap text-xs text-[#62625d]">
                    <div>评分 {item.shopRating.toFixed(2)}</div>
                    <div>退货 {item.returnRate.toFixed(1)}%</div>
                  </td>
                  <td data-label="综合推荐分" className="numTabular whitespace-nowrap">
                    <span
                      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-bold ${
                        item.aiScore >= 85
                          ? 'bg-[#dcfce7] text-[#15803d]'
                          : 'bg-[#efefeb] text-[#141413]'
                      }`}
                    >
                      {item.aiScore.toFixed(1)}
                    </span>
                  </td>
                  <td data-label="操作" className="whitespace-nowrap">
                    <button
                      type="button"
                      onClick={() => onSelectForViralLab(item)}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#ea580c] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#c2410c]"
                    >
                      进入爆款拆解
                      <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 手动新增商品原生 <dialog> */}
      <dialog
        ref={addDialogRef}
        aria-labelledby={addTitleId}
        className="merchDialog"
        {...({ closedby: 'any' } as Record<string, string>)}
      >
        <div className="flex items-center justify-between border-b border-[#e4e4df] px-6 py-4">
          <h1 id={addTitleId} className="text-base font-semibold text-[#141413]">
            录入新商品并自动计算多因子评分
          </h1>
          <button
            type="button"
            onClick={() => addDialogRef.current?.close()}
            aria-label="关闭弹窗"
            className="rounded-lg p-1.5 text-[#62625d] hover:bg-[#efefeb]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <form onSubmit={handleCreateSubmit} className="space-y-4 px-6 py-5">
          <div>
            <label htmlFor="prd-title" className="mb-1 block text-sm font-medium text-[#141413]">
              商品名称
            </label>
            <input
              id="prd-title"
              type="text"
              required
              minLength={2}
              autoFocus
              placeholder="例如：大容量不锈钢保温咖啡杯 500ml"
              value={formTitle}
              onChange={(e) => setFormTitle(e.target.value)}
              className="merchFieldInput"
            />
            <div className="merchFieldError">请输入至少 2 个字符的商品名称。</div>
          </div>

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div>
              <label htmlFor="prd-cat" className="mb-1 block text-xs font-medium text-[#62625d]">
                类目
              </label>
              <input
                id="prd-cat"
                type="text"
                required
                value={formCategory}
                onChange={(e) => setFormCategory(e.target.value)}
                className="merchFieldInput"
              />
            </div>
            <div>
              <label htmlFor="prd-price" className="mb-1 block text-xs font-medium text-[#62625d]">
                售价 (¥)
              </label>
              <input
                id="prd-price"
                type="number"
                step="0.1"
                min="0.1"
                required
                value={formPrice}
                onChange={(e) => setFormPrice(e.target.value)}
                className="merchFieldInput numTabular"
              />
            </div>
            <div>
              <label htmlFor="prd-comm" className="mb-1 block text-xs font-medium text-[#62625d]">
                佣金率 (%)
              </label>
              <input
                id="prd-comm"
                type="number"
                step="0.5"
                min="0"
                max="90"
                required
                value={formCommission}
                onChange={(e) => setFormCommission(e.target.value)}
                className="merchFieldInput numTabular"
              />
            </div>
            <div>
              <label htmlFor="prd-ret" className="mb-1 block text-xs font-medium text-[#62625d]">
                退货率 (%)
              </label>
              <input
                id="prd-ret"
                type="number"
                step="0.1"
                min="0"
                max="100"
                required
                value={formReturnRate}
                onChange={(e) => setFormReturnRate(e.target.value)}
                className="merchFieldInput numTabular"
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <label htmlFor="prd-rating" className="mb-1 block text-xs font-medium text-[#62625d]">
                店铺评分 (1.0-5.0)
              </label>
              <input
                id="prd-rating"
                type="number"
                step="0.01"
                min="1"
                max="5"
                required
                value={formRating}
                onChange={(e) => setFormRating(e.target.value)}
                className="merchFieldInput numTabular"
              />
            </div>
            <div className="sm:col-span-2">
              <label htmlFor="prd-points" className="mb-1 block text-xs font-medium text-[#62625d]">
                核心卖点（用 | 分隔）
              </label>
              <input
                id="prd-points"
                type="text"
                value={formPoints}
                onChange={(e) => setFormPoints(e.target.value)}
                className="merchFieldInput"
              />
            </div>
          </div>

          <div className="flex justify-end gap-2 border-t border-[#e4e4df] pt-4">
            <button
              type="button"
              onClick={() => addDialogRef.current?.close()}
              className="rounded-lg border border-[#e4e4df] px-4 py-2 text-sm text-[#62625d] hover:bg-[#efefeb]"
            >
              取消
            </button>
            <button
              type="submit"
              className="rounded-lg bg-[#ea580c] px-5 py-2 text-sm font-semibold text-white hover:bg-[#c2410c]"
            >
              保存并打分
            </button>
          </div>
        </form>
      </dialog>
    </div>
  )
}
