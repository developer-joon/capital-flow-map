export type InvestorMode = 'all' | 'retail' | 'institution' | 'foreign'
export type Period = '1D' | '1W' | '1M' | '3M' | '6M' | '1Y'

export type SectorDefinition = {
  id: string
  name: string
  subtitle: string
  x: number
  y: number
  color: string
  accent: string
}

export type DisplayCategory = 'all' | 'kr-equity' | 'crypto' | 'commodity' | 'macro' | 'realestate'

export type MarketNodeMetadata = {
  id: string
  label: string
  assetClass?: string
  group?: string
  level?: string
  region?: string
  source?: string
  status?: 'live' | 'candidate' | string
  subtitle?: string
}

export type DisplayPolicy = {
  maxNodes?: number
  selection?: {
    topInflow?: number
    topOutflow?: number
    pinned?: string[]
  }
}

export type InvestorNetBuyScore = Record<Exclude<InvestorMode, 'all'>, number>

export type SourceQuality = {
  marketPressure?: string
}

export type DataQuality = {
  level: 'high' | 'medium' | 'medium-low' | 'low' | 'unknown'
  label: string
  caption: string
}

export type SectorMarketSnapshot = {
  sectorId: string
  tradedValueScore: number
  priceMomentumScore: number
  netBuyScore: InvestorNetBuyScore
  volatilityHeat: number
  liquidityTrend: number
  narrative: string
  sourceQuality?: SourceQuality
}

export type CapitalFlowDataset = {
  updatedAt: string
  source: string
  dateRange?: { from: string; to: string }
  universe?: {
    version?: number
    totalNodes?: number
    liveNodes?: number
    candidateNodes?: number
    liveSectorIds?: string[]
  }
  displayPolicy?: DisplayPolicy
  nodeMetadata?: MarketNodeMetadata[]
  notes?: string[]
  snapshots: SectorMarketSnapshot[]
}

export type SectorFlow = {
  sector: SectorDefinition
  flow: number
  level: '폭우' | '강한 유입' | '보통' | '얕은 흐름'
  narrative: string
  dataQuality: DataQuality
  sourceQuality?: SourceQuality
  drivers: {
    tradedValue: number
    priceMomentum: number
    netBuy: number
    volatility: number
    liquidityTrend: number
  }
}

export const investorModes: Array<{ id: InvestorMode; label: string; caption: string }> = [
  { id: 'all', label: '전체', caption: '시장 전체 유동성' },
  { id: 'retail', label: '개인', caption: '개인 추격·관심 흐름' },
  { id: 'institution', label: '기관', caption: '기관성 누적 매수' },
  { id: 'foreign', label: '외국인', caption: '달러성 자금 유입' },
]

export const periods: Period[] = ['1D', '1W', '1M', '3M', '6M', '1Y']

export const displayCategories: Array<{ id: DisplayCategory; label: string; caption: string }> = [
  { id: 'all', label: '전체', caption: 'Top movers' },
  { id: 'kr-equity', label: '국내 주식', caption: 'KR themes' },
  { id: 'crypto', label: '크립토', caption: 'Coins' },
  { id: 'commodity', label: '원자재', caption: 'Energy · metals' },
  { id: 'macro', label: '매크로', caption: 'FX · bonds' },
  { id: 'realestate', label: '부동산', caption: 'Slow data' },
]

const periodProfiles: Record<Period, { momentumWeight: number; netBuyWeight: number; trendWeight: number; smoothing: number }> = {
  '1D': { momentumWeight: 0.28, netBuyWeight: 0.26, trendWeight: 0.12, smoothing: 1 },
  '1W': { momentumWeight: 0.24, netBuyWeight: 0.28, trendWeight: 0.16, smoothing: 0.96 },
  '1M': { momentumWeight: 0.2, netBuyWeight: 0.28, trendWeight: 0.22, smoothing: 1.02 },
  '3M': { momentumWeight: 0.16, netBuyWeight: 0.25, trendWeight: 0.28, smoothing: 0.92 },
  '6M': { momentumWeight: 0.13, netBuyWeight: 0.22, trendWeight: 0.34, smoothing: 0.86 },
  '1Y': { momentumWeight: 0.1, netBuyWeight: 0.18, trendWeight: 0.42, smoothing: 0.8 },
}

export const sectors: SectorDefinition[] = [
  { id: 'semiconductor', name: '반도체', subtitle: 'AI · HBM · 장비', x: 28, y: 35, color: '#5cf2ff', accent: '#0ea5e9' },
  { id: 'crypto', name: '코인', subtitle: 'BTC · ETH · 알트', x: 52, y: 28, color: '#c084fc', accent: '#8b5cf6' },
  { id: 'defense', name: '방산', subtitle: '수출 · 지정학 · 수주', x: 73, y: 38, color: '#34d399', accent: '#10b981' },
  { id: 'materials', name: '자재', subtitle: '철강 · 화학 · 원자재', x: 35, y: 57, color: '#f59e0b', accent: '#d97706' },
  { id: 'construction', name: '건설', subtitle: 'SOC · 재건 · 인프라', x: 17, y: 58, color: '#fb7185', accent: '#e11d48' },
  { id: 'realestate', name: '부동산', subtitle: '거래량 · 금리 · 심리', x: 58, y: 60, color: '#fdba74', accent: '#ea580c' },
  { id: 'energy', name: '에너지', subtitle: '전력 · 원전 · 유가', x: 80, y: 56, color: '#fde047', accent: '#eab308' },
  { id: 'finance', name: '금융', subtitle: '은행 · 보험 · 증권', x: 23, y: 64, color: '#60a5fa', accent: '#2563eb' },
  { id: 'ai', name: 'AI / 소프트웨어', subtitle: 'SaaS · 에이전트 · 클라우드', x: 48, y: 64, color: '#a7f3d0', accent: '#14b8a6' },
  { id: 'gold-dollar', name: '금 / 달러', subtitle: '안전자산 · 환율', x: 72, y: 52, color: '#e5e7eb', accent: '#94a3b8' },
]

// 실데이터 연동 전까지 사용하는 정규화된 mock snapshot입니다.
// 모든 값은 0~100 스케일이며, 실제 API를 붙일 때도 이 shape으로 정규화하면 UI를 유지할 수 있습니다.
export const mockMarketSnapshots: SectorMarketSnapshot[] = [
  {
    sectorId: 'semiconductor',
    tradedValueScore: 96,
    priceMomentumScore: 91,
    netBuyScore: { retail: 68, institution: 88, foreign: 98 },
    volatilityHeat: 64,
    liquidityTrend: 93,
    narrative: '외국인과 기관 흐름이 동시에 굵어지는 핵심 축입니다.',
  },
  {
    sectorId: 'crypto',
    tradedValueScore: 89,
    priceMomentumScore: 94,
    netBuyScore: { retail: 97, institution: 42, foreign: 76 },
    volatilityHeat: 86,
    liquidityTrend: 82,
    narrative: '개인 자금과 글로벌 위험선호가 가장 빠르게 반응합니다.',
  },
  {
    sectorId: 'defense',
    tradedValueScore: 77,
    priceMomentumScore: 72,
    netBuyScore: { retail: 62, institution: 91, foreign: 78 },
    volatilityHeat: 38,
    liquidityTrend: 86,
    narrative: '기관성 자금이 안정적으로 누적되는 방어적 성장 섹터입니다.',
  },
  {
    sectorId: 'materials',
    tradedValueScore: 64,
    priceMomentumScore: 58,
    netBuyScore: { retail: 66, institution: 63, foreign: 72 },
    volatilityHeat: 52,
    liquidityTrend: 61,
    narrative: '원자재 가격과 경기 회복 기대가 연결되는 중간 강도 흐름입니다.',
  },
  {
    sectorId: 'construction',
    tradedValueScore: 46,
    priceMomentumScore: 51,
    netBuyScore: { retail: 72, institution: 36, foreign: 35 },
    volatilityHeat: 44,
    liquidityTrend: 43,
    narrative: '개인 관심은 있지만 기관·외국인 흐름은 아직 얇습니다.',
  },
  {
    sectorId: 'realestate',
    tradedValueScore: 41,
    priceMomentumScore: 38,
    netBuyScore: { retail: 58, institution: 44, foreign: 31 },
    volatilityHeat: 28,
    liquidityTrend: 49,
    narrative: '느린 자산군이라 하루 흐름보다는 주간·월간 축적이 중요합니다.',
  },
  {
    sectorId: 'energy',
    tradedValueScore: 72,
    priceMomentumScore: 69,
    netBuyScore: { retail: 55, institution: 86, foreign: 77 },
    volatilityHeat: 57,
    liquidityTrend: 78,
    narrative: '전력 인프라와 원전 기대가 결합해 비교적 강한 빛을 냅니다.',
  },
  {
    sectorId: 'finance',
    tradedValueScore: 55,
    priceMomentumScore: 47,
    netBuyScore: { retail: 38, institution: 74, foreign: 69 },
    volatilityHeat: 34,
    liquidityTrend: 66,
    narrative: '배당·금리 기대가 있을 때 기관 흐름이 두꺼워집니다.',
  },
  {
    sectorId: 'ai',
    tradedValueScore: 81,
    priceMomentumScore: 78,
    netBuyScore: { retail: 79, institution: 71, foreign: 90 },
    volatilityHeat: 62,
    liquidityTrend: 84,
    narrative: '외국인 위험선호가 살아날 때 반도체 다음으로 밝아지는 영역입니다.',
  },
  {
    sectorId: 'gold-dollar',
    tradedValueScore: 47,
    priceMomentumScore: 45,
    netBuyScore: { retail: 42, institution: 55, foreign: 81 },
    volatilityHeat: 31,
    liquidityTrend: 57,
    narrative: '위험 회피가 커질 때 조용하지만 꾸준히 자금이 고입니다.',
  },
]

function clamp(value: number, min = 0, max = 100) {
  return Math.max(min, Math.min(max, value))
}

function average(values: number[]) {
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

function investorNetBuy(snapshot: SectorMarketSnapshot, mode: InvestorMode) {
  if (mode === 'all') return average(Object.values(snapshot.netBuyScore))
  return snapshot.netBuyScore[mode]
}

export function capitalFlowLevel(flow: number): SectorFlow['level'] {
  if (flow > 80) return '폭우'
  if (flow > 65) return '강한 유입'
  if (flow > 45) return '보통'
  return '얕은 흐름'
}

export function calculateCapitalFlowScore(snapshot: SectorMarketSnapshot, mode: InvestorMode, period: Period) {
  const profile = periodProfiles[period]
  const netBuy = investorNetBuy(snapshot, mode)
  const tradedValueWeight = 1 - profile.momentumWeight - profile.netBuyWeight - profile.trendWeight - 0.08

  // Capital Flow Score = 거래대금 + 가격 모멘텀 + 투자자별 순매수 + 중기 유동성 추세 - 과열 패널티.
  // 실데이터 연결 시 각 입력만 0~100으로 정규화하면 이 산식은 그대로 재사용할 수 있습니다.
  const rawScore =
    snapshot.tradedValueScore * tradedValueWeight +
    snapshot.priceMomentumScore * profile.momentumWeight +
    netBuy * profile.netBuyWeight +
    snapshot.liquidityTrend * profile.trendWeight -
    Math.max(0, snapshot.volatilityHeat - 72) * 0.08

  return clamp(rawScore * profile.smoothing)
}

export function buildSectorFlows(mode: InvestorMode, period: Period, snapshots: SectorMarketSnapshot[] = mockMarketSnapshots): SectorFlow[] {
  const snapshotsBySector = new Map([...mockMarketSnapshots, ...snapshots].map((snapshot) => [snapshot.sectorId, snapshot]))

  return sectors
    .map((sector) => {
      const snapshot = snapshotsBySector.get(sector.id)
      if (!snapshot) {
        throw new Error(`Missing market snapshot for sector: ${sector.id}`)
      }

      return buildSectorFlow(sector, snapshot, mode, period)
    })
    .sort((a, b) => b.flow - a.flow)
}

const assetClassPalette: Record<string, { color: string; accent: string; zone: { x: number; y: number; width: number; height: number } }> = {
  equity: { color: '#5cf2ff', accent: '#0ea5e9', zone: { x: 15, y: 35, width: 38, height: 30 } },
  crypto: { color: '#c084fc', accent: '#8b5cf6', zone: { x: 34, y: 34, width: 36, height: 32 } },
  commodity: { color: '#fde047', accent: '#eab308', zone: { x: 52, y: 32, width: 38, height: 30 } },
  macro: { color: '#e5e7eb', accent: '#94a3b8', zone: { x: 50, y: 36, width: 34, height: 22 } },
  fx: { color: '#e5e7eb', accent: '#94a3b8', zone: { x: 34, y: 44, width: 22, height: 18 } },
  bond: { color: '#93c5fd', accent: '#2563eb', zone: { x: 30, y: 58, width: 24, height: 10 } },
  cash: { color: '#bbf7d0', accent: '#16a34a', zone: { x: 62, y: 56, width: 24, height: 18 } },
  realestate: { color: '#fdba74', accent: '#ea580c', zone: { x: 43, y: 56, width: 23, height: 16 } },
}

function isOneOf(source: string, values: string[]) {
  return values.some((value) => source.includes(value))
}

export function classifyDataQuality(sourceQuality?: SourceQuality): DataQuality {
  const source = sourceQuality?.marketPressure ?? ''
  if (!source) return { level: 'unknown', label: '출처 미확인', caption: 'sourceQuality 없음' }
  if (isOneOf(source, ['pykrx', 'upbit', 'binance'])) {
    return { level: 'high', label: '실데이터', caption: '거래소/시장 원천 데이터' }
  }
  if (isOneOf(source, ['yahoo_macro', 'yahoo_energy'])) {
    return { level: 'medium', label: '시장 데이터', caption: '공개 시장 시세 기반' }
  }
  if (isOneOf(source, ['yahoo_realestate_market_proxy', 'proxy'])) {
    return { level: 'medium-low', label: '시장 proxy', caption: '상장시장 기반 추정치' }
  }
  if (isOneOf(source, ['manual_csv', 'csv_fallback'])) {
    return { level: 'low', label: '수동 fallback', caption: 'CSV/수동 입력값' }
  }
  return { level: 'unknown', label: '출처 미확인', caption: source }
}

function buildSectorFlow(sector: SectorDefinition, snapshot: SectorMarketSnapshot, mode: InvestorMode, period: Period): SectorFlow {
  const flow = Math.round(calculateCapitalFlowScore(snapshot, mode, period))
  return {
    sector,
    flow,
    level: capitalFlowLevel(flow),
    narrative: snapshot.narrative,
    dataQuality: classifyDataQuality(snapshot.sourceQuality),
    sourceQuality: snapshot.sourceQuality,
    drivers: {
      tradedValue: snapshot.tradedValueScore,
      priceMomentum: snapshot.priceMomentumScore,
      netBuy: Math.round(investorNetBuy(snapshot, mode)),
      volatility: snapshot.volatilityHeat,
      liquidityTrend: snapshot.liquidityTrend,
    },
  }
}

function stableHash(value: string) {
  let hash = 0
  for (let index = 0; index < value.length; index += 1) {
    hash = (hash * 31 + value.charCodeAt(index)) >>> 0
  }
  return hash
}

function dynamicSectorDefinition(metadata: MarketNodeMetadata | undefined, snapshot: SectorMarketSnapshot, index: number, total: number): SectorDefinition {
  const staticDefinition = sectors.find((sector) => sector.id === snapshot.sectorId)
  if (staticDefinition) return staticDefinition

  const assetClass = metadata?.assetClass ?? 'equity'
  const palette = assetClassPalette[assetClass] ?? assetClassPalette.equity
  const safeTotal = Math.max(1, total)
  const columns = Math.ceil(Math.sqrt(safeTotal))
  const row = Math.floor(index / columns)
  const column = index % columns
  const xStep = palette.zone.width / Math.max(1, columns - 1)
  const yStep = palette.zone.height / Math.max(1, Math.ceil(safeTotal / columns) - 1)
  const jitter = (stableHash(snapshot.sectorId) % 7) - 3

  return {
    id: snapshot.sectorId,
    name: metadata?.label ?? snapshot.sectorId,
    subtitle: metadata?.subtitle ?? metadata?.group ?? metadata?.assetClass ?? '시장 노드',
    x: clamp(palette.zone.x + column * xStep + jitter * 0.45, 10, 90),
    y: clamp(palette.zone.y + row * yStep + jitter * 0.25, 28, 68),
    color: palette.color,
    accent: palette.accent,
  }
}

function matchesDisplayCategory(metadata: MarketNodeMetadata | undefined, category: DisplayCategory) {
  if (category === 'all') return true
  if (category === 'kr-equity') return metadata?.assetClass === 'equity' && (metadata?.region === 'KR' || metadata?.group === '국내 주식')
  if (category === 'commodity') return metadata?.assetClass === 'commodity'
  if (category === 'macro') return ['macro', 'fx', 'bond', 'cash'].includes(metadata?.assetClass ?? '')
  return metadata?.assetClass === category
}

function selectedDisplayIds(scored: SectorFlow[], policy?: DisplayPolicy) {
  const maxNodes = clamp(policy?.maxNodes ?? scored.length, 1, scored.length)
  const topInflow = Math.min(policy?.selection?.topInflow ?? scored.length, scored.length)
  const topOutflow = Math.min(policy?.selection?.topOutflow ?? 0, scored.length)
  const pinned = policy?.selection?.pinned ?? []
  const selected = new Set<string>()

  pinned.forEach((id) => {
    if (scored.some((flow) => flow.sector.id === id)) selected.add(id)
  })

  scored.slice(0, topInflow).forEach((flow) => selected.add(flow.sector.id))
  ;[...scored].sort((a, b) => a.flow - b.flow).slice(0, topOutflow).forEach((flow) => selected.add(flow.sector.id))

  if (selected.size < maxNodes) {
    scored.forEach((flow) => {
      if (selected.size < maxNodes) selected.add(flow.sector.id)
    })
  }

  return selected
}

export function buildDisplaySectorFlows(mode: InvestorMode, period: Period, dataset?: CapitalFlowDataset, category: DisplayCategory = 'all'): SectorFlow[] {
  if (!dataset) return buildSectorFlows(mode, period)

  const metadataById = new Map((dataset.nodeMetadata ?? []).map((metadata) => [metadata.id, metadata]))
  const snapshots = dataset.snapshots.filter((snapshot) => matchesDisplayCategory(metadataById.get(snapshot.sectorId), category))
  if (snapshots.length === 0) return []

  const dynamicDefinitions = snapshots.map((snapshot, index) => dynamicSectorDefinition(metadataById.get(snapshot.sectorId), snapshot, index, snapshots.length))
  const scored = snapshots
    .map((snapshot, index) => buildSectorFlow(dynamicDefinitions[index], snapshot, mode, period))
    .sort((a, b) => b.flow - a.flow)
  const selected = selectedDisplayIds(scored, dataset.displayPolicy)

  return scored.filter((flow) => selected.has(flow.sector.id)).slice(0, dataset.displayPolicy?.maxNodes ?? scored.length)
}
