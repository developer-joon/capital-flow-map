import { useEffect, useMemo, useRef, useState } from 'react'
import { Application, Container, Graphics } from 'pixi.js'
import {
  Activity,
  Banknote,
  Bitcoin,
  Building2,
  Clock3,
  Cpu,
  Factory,
  Focus,
  Gem,
  Landmark,
  Maximize2,
  Minimize2,
  Pickaxe,
  Radar,
  Shield,
  Sparkles,
  Zap,
} from 'lucide-react'
import './App.css'
import {
  buildDisplaySectorFlows,
  displayCategories,
  periods,
  type CapitalFlowDataset,
  type DisplayCategory,
  type InvestorMode,
  type Period,
  type SectorDefinition,
  type SectorFlow,
} from './flowModel'

const sectorIcons: Record<string, typeof Cpu> = {
  semiconductor: Cpu,
  crypto: Bitcoin,
  defense: Shield,
  materials: Pickaxe,
  construction: Building2,
  realestate: Landmark,
  energy: Zap,
  finance: Banknote,
  ai: Sparkles,
  'gold-dollar': Gem,
}

const modeParticleSymbol: Record<InvestorMode, string> = {
  all: '₩',
  retail: '₩',
  institution: '●',
  foreign: '$',
}

type FlowParticle = {
  sector: SectorDefinition
  flow: number
  progress: number
  speed: number
  lane: number
  radius: number
  alpha: number
  wobble: number
  graphic: Graphics
}

function hexToNumber(color: string) {
  return Number.parseInt(color.replace('#', ''), 16)
}

function cubicPoint(t: number, p0: number, p1: number, p2: number, p3: number) {
  const oneMinusT = 1 - t
  return oneMinusT ** 3 * p0 + 3 * oneMinusT ** 2 * t * p1 + 3 * oneMinusT * t ** 2 * p2 + t ** 3 * p3
}

function riverPointForSector(sector: SectorDefinition, progress: number, width: number, height: number) {
  const scaleX = width / 1000
  const scaleY = height / 1000
  const targetX = sector.x * 10
  const targetY = sector.y * 10 - 46
  const deltaX = targetX - 500
  const splitY = 250 + Math.max(0, targetY - 280) * 0.16

  if (progress < 0.28) {
    const t = progress / 0.28
    return {
      x: cubicPoint(t, 500, 500, 500, 500) * scaleX,
      y: cubicPoint(t, 58, 112, 168, splitY) * scaleY,
    }
  }

  const t = (progress - 0.28) / 0.72
  const controlOneX = 500 + deltaX * 0.14
  const controlTwoX = 500 + deltaX * 0.72
  const controlTwoY = targetY - 130
  return {
    x: cubicPoint(t, 500, controlOneX, controlTwoX, targetX) * scaleX,
    y: cubicPoint(t, splitY, splitY + 60, controlTwoY, targetY) * scaleY,
  }
}

function particleTargetCount(flow: number, focusMode: boolean, selected: boolean) {
  const base = Math.round(8 + flow * 0.48)
  if (!focusMode) return base
  return selected ? Math.round(base * 1.45) : Math.round(base * 0.34)
}

function formatClock() {
  return new Intl.DateTimeFormat('ko-KR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(new Date())
}

function formatUpdatedAt(value: string | null) {
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('ko-KR', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(date)
}

function riverPathForSector(sector: SectorDefinition) {
  const targetX = sector.x * 10
  const targetY = sector.y * 10 - 46
  const deltaX = targetX - 500
  const splitY = 250 + Math.max(0, targetY - 280) * 0.16
  const controlOneX = 500 + deltaX * 0.14
  const controlTwoX = 500 + deltaX * 0.72
  const controlTwoY = targetY - 130

  return `M 500 100 C 500 155 500 205 500 ${splitY} C ${controlOneX} ${splitY + 60}, ${controlTwoX} ${controlTwoY}, ${targetX} ${targetY}`
}

function CapitalParticleField({
  flows,
  selectedId,
  focusMode,
}: {
  flows: Array<{ sector: SectorDefinition; flow: number }>
  selectedId: string
  focusMode: boolean
}) {
  const hostRef = useRef<HTMLDivElement | null>(null)

  useEffect(() => {
    const host = hostRef.current
    if (!host) return undefined

    let disposed = false
    let app: Application | null = null
    const particles: FlowParticle[] = []

    const createParticle = (sector: SectorDefinition, flow: number) => {
      const graphic = new Graphics()
      const intensity = flow / 100
      return {
        sector,
        flow,
        progress: Math.random(),
        speed: 0.0018 + intensity * 0.0032 + Math.random() * 0.0018,
        lane: (Math.random() - 0.5) * (10 + intensity * 22),
        radius: 1.8 + intensity * 4.2 + Math.random() * 2.4,
        alpha: 0.28 + intensity * 0.52,
        wobble: Math.random() * Math.PI * 2,
        graphic,
      }
    }

    const boot = async () => {
      const nextApp = new Application()
      await nextApp.init({
        resizeTo: host,
        backgroundAlpha: 0,
        antialias: true,
        autoDensity: true,
        resolution: Math.min(window.devicePixelRatio || 1, 2),
      })

      if (disposed) {
        nextApp.destroy(true)
        return
      }

      app = nextApp
      host.appendChild(nextApp.canvas)
      const layer = new Container()
      nextApp.stage.addChild(layer)

      flows.forEach(({ sector, flow }) => {
        const selected = sector.id === selectedId
        const count = particleTargetCount(flow, focusMode, selected)
        Array.from({ length: count }).forEach(() => {
          const particle = createParticle(sector, flow)
          particles.push(particle)
          layer.addChild(particle.graphic)
        })
      })

      nextApp.ticker.add((ticker) => {
        const width = nextApp.renderer.width / nextApp.renderer.resolution
        const height = nextApp.renderer.height / nextApp.renderer.resolution
        const delta = ticker.deltaTime

        particles.forEach((particle) => {
          particle.progress += particle.speed * delta
          if (particle.progress > 1) {
            particle.progress = 0
            particle.lane = (Math.random() - 0.5) * (10 + (particle.flow / 100) * 24)
          }

          const point = riverPointForSector(particle.sector, particle.progress, width, height)
          const wobble = Math.sin(performance.now() / 480 + particle.wobble + particle.progress * 12) * particle.lane
          const color = hexToNumber(particle.sector.color)
          const tailAlpha = particle.alpha * (0.42 + particle.progress * 0.46)

          particle.graphic.clear()
          particle.graphic.circle(0, 0, particle.radius * 3.2).fill({ color, alpha: tailAlpha * 0.14 })
          particle.graphic.circle(0, 0, particle.radius * 1.45).fill({ color, alpha: tailAlpha * 0.28 })
          particle.graphic.circle(0, 0, particle.radius).fill({ color: 0xffffff, alpha: Math.min(0.9, tailAlpha + 0.18) })
          particle.graphic.x = point.x + wobble
          particle.graphic.y = point.y
        })
      })
    }

    void boot()

    return () => {
      disposed = true
      particles.forEach((particle) => particle.graphic.destroy())
      if (app) {
        app.destroy(true)
      }
      host.replaceChildren()
    }
  }, [flows, focusMode, selectedId])

  return <div ref={hostRef} className="particle-field" aria-hidden="true" />
}

function CapitalRiver({
  flows,
  mode,
  selectedId,
  focusMode,
}: {
  flows: Array<{ sector: SectorDefinition; flow: number }>
  mode: InvestorMode
  selectedId: string
  focusMode: boolean
}) {
  const totalPressure = Math.round(flows.reduce((sum, item) => sum + item.flow, 0) / flows.length)
  const mainWidth = 18 + totalPressure * 0.24
  const topFlows = flows.slice(0, 4)

  return (
    <svg className="capital-river" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true">
      <defs>
        <linearGradient id="mainRiverGradient" x1="0" x2="0" y1="0" y2="1">
          <stop offset="0%" stopColor="#e0fbff" stopOpacity="0.92" />
          <stop offset="42%" stopColor="#5cf2ff" stopOpacity="0.72" />
          <stop offset="100%" stopColor="#8b5cf6" stopOpacity="0.2" />
        </linearGradient>
        <filter id="riverGlow" x="-30%" y="-30%" width="160%" height="160%">
          <feGaussianBlur stdDeviation="8" result="blur" />
          <feMerge>
            <feMergeNode in="blur" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
        <filter id="liquidWarp" x="-24%" y="-24%" width="148%" height="148%">
          <feTurbulence baseFrequency="0.011 0.034" numOctaves="2" seed="7" result="noise">
            <animate attributeName="baseFrequency" dur="7s" values="0.009 0.03;0.017 0.044;0.009 0.03" repeatCount="indefinite" />
          </feTurbulence>
          <feDisplacementMap in="SourceGraphic" in2="noise" scale="10" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>

      <path
        className="river-main river-main-back"
        d="M 500 58 C 500 112 500 168 500 248"
        pathLength="100"
        strokeWidth={mainWidth + 24}
      />
      <path
        className="river-main river-main-core"
        d="M 500 58 C 500 112 500 168 500 248"
        pathLength="100"
        strokeWidth={mainWidth}
      />

      {flows.map(({ sector, flow }) => {
        const path = riverPathForSector(sector)
        const width = 3 + flow * 0.15
        const intensity = flow / 100
        const dropCount = Math.max(2, Math.round(flow / 22))

        const isSelected = sector.id === selectedId
        const branchClass = `river-branch ${focusMode && !isSelected ? 'branch-muted' : ''} ${isSelected ? 'branch-selected' : ''}`

        return (
          <g key={sector.id} className={branchClass} style={{ '--sector-color': sector.color, '--intensity': intensity } as React.CSSProperties}>
            <path className="branch-halo" d={path} pathLength="100" strokeWidth={width + 17} />
            <path className="branch-core" d={path} pathLength="100" strokeWidth={width} />
            {Array.from({ length: dropCount }).map((_, index) => {
              const duration = Math.max(2.7, 5.6 - intensity * 2.1)
              const begin = `${-(index * duration) / dropCount - ((sector.x + sector.y) % 5) * 0.18}s`
              const radius = 4.6 + intensity * 6.5 + (index % 2) * 1.8
              return (
                <g key={index} className="river-drop">
                  <circle r={radius} fill={sector.color} opacity={0.38 + intensity * 0.55}>
                    <animateMotion dur={`${duration}s`} begin={begin} repeatCount="indefinite" path={path} rotate="auto" />
                  </circle>
                  {index % 3 === 0 && (
                    <text className="river-symbol" textAnchor="middle" dominantBaseline="central" fontSize={radius * 1.35}>
                      {modeParticleSymbol[mode]}
                      <animateMotion dur={`${duration}s`} begin={begin} repeatCount="indefinite" path={path} rotate="auto" />
                    </text>
                  )}
                </g>
              )
            })}
          </g>
        )
      })}

      {topFlows.map(({ sector }, index) => {
        const path = riverPathForSector(sector)
        return <path key={sector.id} className={`river-highlight river-highlight-${index}`} d={path} pathLength="100" />
      })}
    </svg>
  )
}

function SectorNode({
  sector,
  flow,
  selected,
  focusMode,
  totalNodes,
  onSelect,
}: {
  sector: SectorDefinition
  flow: number
  selected: boolean
  focusMode: boolean
  totalNodes: number
  onSelect: () => void
}) {
  const Icon = sectorIcons[sector.id] ?? Activity
  const densityScale = totalNodes > 14 ? 0.78 : 1
  const size = (82 + flow * 0.86) * densityScale
  const ring = (16 + flow * 0.34) * densityScale
  const pulse = 2.8 - flow / 70

  return (
    <button
      className={`sector-node ${selected ? 'selected' : ''} ${focusMode && !selected ? 'muted' : ''}`}
      onClick={onSelect}
      style={
        {
          left: `${sector.x}%`,
          top: `${sector.y}%`,
          width: `${size}px`,
          height: `${size}px`,
          '--sector-color': sector.color,
          '--sector-accent': sector.accent,
          '--flow': flow,
          '--ring': `${ring}px`,
          '--pulse': `${Math.max(1.15, pulse)}s`,
        } as React.CSSProperties
      }
      aria-label={`${sector.name} 자금 흐름 ${Math.round(flow)}`}
    >
      <span className="node-aura" />
      <span className="node-vortex" />
      <span className="node-vortex node-vortex-secondary" />
      <span className="node-orbit" />
      <span className="node-core">
        <Icon size={Math.max(24, Math.min(38, size * 0.26))} />
      </span>
      <span className="node-label">
        <strong>{sector.name}</strong>
        <small>{sector.subtitle}</small>
      </span>
      <span className="flow-badge">{flow > 80 ? '폭우' : flow > 65 ? '강한 유입' : flow > 45 ? '보통' : '얕은 흐름'}</span>
    </button>
  )
}

function App() {
  const mode: InvestorMode = 'all'
  const [period, setPeriod] = useState<Period>('1D')
  const [displayCategory, setDisplayCategory] = useState<DisplayCategory>('all')
  const [selectedId, setSelectedId] = useState('semiconductor')
  const [frameMode, setFrameMode] = useState(() => new URLSearchParams(window.location.search).get('frame') === '1')
  const [focusMode, setFocusMode] = useState(() => new URLSearchParams(window.location.search).get('focus') !== '0')
  const [clock, setClock] = useState(formatClock())
  const [dataset, setDataset] = useState<CapitalFlowDataset | null>(null)
  const [datasetUpdatedAt, setDatasetUpdatedAt] = useState<string | null>(null)

  const flows = useMemo<SectorFlow[]>(
    () => buildDisplaySectorFlows(mode, period, dataset ?? undefined, displayCategory),
    [dataset, displayCategory, mode, period],
  )
  const updatedLabel = formatUpdatedAt(datasetUpdatedAt) ?? clock
  const universeSummary = dataset?.universe

  useEffect(() => {
    const timer = window.setInterval(() => setClock(formatClock()), 1000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    let cancelled = false

    fetch('/data/capital-flow-latest.json', { cache: 'no-store' })
      .then((response) => {
        if (!response.ok) throw new Error(`capital-flow data ${response.status}`)
        return response.json() as Promise<CapitalFlowDataset>
      })
      .then((dataset) => {
        if (cancelled) return
        setDataset(dataset)
        setDatasetUpdatedAt(dataset.updatedAt)
      })
      .catch((error: unknown) => {
        console.warn('Using bundled mock capital-flow data:', error)
      })

    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!frameMode || flows.length === 0) return undefined

    const timer = window.setInterval(() => {
      setSelectedId((current) => {
        const currentIndex = flows.findIndex(({ sector }) => sector.id === current)
        return flows[(currentIndex + 1) % Math.min(flows.length, 5)].sector.id
      })
    }, 5200)

    return () => window.clearInterval(timer)
  }, [flows, frameMode])

  const selected = flows.find(({ sector }) => sector.id === selectedId) ?? flows[0]
  const totalPressure = Math.round(flows.reduce((sum, item) => sum + item.flow, 0) / flows.length)

  return (
    <main className={`capital-shell ${frameMode ? 'frame-mode' : ''} ${focusMode ? 'focus-mode' : ''}`}>
      <div className="ambient-grid" />
      <div className="aurora aurora-one" />
      <div className="aurora aurora-two" />

      <header className="topbar">
        <div>
          <p className="eyebrow"><Radar size={16} /> Capital Flow Map · Live Data Pipeline</p>
          <h1>돈의 흐름 지도</h1>
        </div>
        <div className="top-actions">
          <button className={focusMode ? 'active' : ''} onClick={() => setFocusMode((value) => !value)}>
            <Focus size={16} />
            집중 흐름
          </button>
          <button className={frameMode ? 'active' : ''} onClick={() => setFrameMode((value) => !value)}>
            {frameMode ? <Minimize2 size={16} /> : <Maximize2 size={16} />}
            Frame Mode
          </button>
        </div>
        <div className="status-card">
          <Clock3 size={18} />
          <div>
            <span>{datasetUpdatedAt ? '실데이터 기준' : '업데이트 기준'}</span>
            <strong>{updatedLabel}</strong>
          </div>
        </div>
      </header>

      <section className="control-strip" aria-label="자금 흐름 기간 필터">
        <div className="data-source-pill">
          <strong>전체 자금 흐름</strong>
          <span>개인·기관·외국인 구분은 실제 수급 확보 전까지 제외</span>
        </div>
        <div className="universe-pill">
          <strong>{universeSummary ? `${universeSummary.liveNodes ?? flows.length}/${universeSummary.totalNodes ?? flows.length}` : `${flows.length}/${flows.length}`}</strong>
          <span>표시 {flows.length}개 · 후보 {universeSummary?.candidateNodes ?? 0}개</span>
        </div>
        <div className="periods">
          {periods.map((item) => (
            <button key={item} className={period === item ? 'active' : ''} onClick={() => setPeriod(item)}>
              {item}
            </button>
          ))}
        </div>
      </section>

      <section className="category-strip" aria-label="투자 분류 필터">
        {displayCategories.map((category) => (
          <button key={category.id} className={displayCategory === category.id ? 'active' : ''} onClick={() => setDisplayCategory(category.id)}>
            <strong>{category.label}</strong>
            <span>{category.caption}</span>
          </button>
        ))}
      </section>

      <section className="dashboard-grid">
        <div className={`map-stage ${flows.length > 14 ? 'dense-map' : ''}`}>
          <div className="rain-source">
            <span className="source-line" />
            <div className="source-copy">
              <Banknote size={18} />
              <span>유동성 구름</span>
              <strong>흐름 압력 {totalPressure}</strong>
            </div>
          </div>

          <div className="flow-layer">
            <CapitalParticleField flows={flows} selectedId={selected.sector.id} focusMode={focusMode} />
            <CapitalRiver flows={flows} mode={mode} selectedId={selected.sector.id} focusMode={focusMode} />
          </div>

          <div className="sector-layer">
            {flows.map(({ sector, flow }) => (
              <SectorNode
                key={sector.id}
                sector={sector}
                flow={flow}
                selected={selected.sector.id === sector.id}
                focusMode={focusMode}
                totalNodes={flows.length}
                onSelect={() => setSelectedId(sector.id)}
              />
            ))}
          </div>

          <div className="map-caption">
            <Activity size={18} />
            숫자보다 흐름이 먼저 보이도록, 강한 섹터일수록 비처럼 떨어지는 돈의 양과 흡수되는 빛이 커집니다.
          </div>
        </div>

        <aside className="insight-panel">
          <div className="panel-header">
            <p className="eyebrow">현재 가장 눈에 띄는 흐름</p>
            <div className="panel-title-row">
              <div>
                <h2>{selected.sector.name}</h2>
                <span>{selected.sector.subtitle}</span>
              </div>
              <div className={`quality-badge quality-${selected.dataQuality.level}`} aria-label={`데이터 품질 ${selected.dataQuality.label}`}>
                <strong>{selected.dataQuality.label}</strong>
                <span>{selected.dataQuality.caption}</span>
              </div>
            </div>
          </div>

          <div className="flow-meter" style={{ '--sector-color': selected.sector.color } as React.CSSProperties}>
            <span style={{ width: `${selected.flow}%` }} />
          </div>

          <p className="narrative">{selected.narrative}</p>

          <div className="source-quality-card">
            <span>데이터 출처</span>
            <strong>{selected.sourceQuality?.marketPressure ?? 'sourceQuality 없음'}</strong>
            <p>{selected.dataQuality.label} · {selected.dataQuality.caption}</p>
          </div>

          <div className="driver-grid" aria-label="Capital Flow Score 구성 요소">
            <div>
              <span>거래대금</span>
              <strong>{selected.drivers.tradedValue}</strong>
            </div>
            <div>
              <span>가격 모멘텀</span>
              <strong>{selected.drivers.priceMomentum}</strong>
            </div>
            <div>
              <span>시장 압력</span>
              <strong>{selected.drivers.netBuy}</strong>
            </div>
            <div>
              <span>중기 유동성</span>
              <strong>{selected.drivers.liquidityTrend}</strong>
            </div>
          </div>

          <div className="score-note">
            Capital Flow Score = 거래대금 + 가격 모멘텀 + 시장 압력 + 중기 유동성 추세 - 과열 패널티
          </div>

          <div className="strength-list">
            {flows.slice(0, 5).map(({ sector, flow }, index) => (
              <button key={sector.id} className={sector.id === selected.sector.id ? 'selected-row' : ''} onClick={() => setSelectedId(sector.id)}>
                <span className="rank">0{index + 1}</span>
                <span className="name">{sector.name}</span>
                <span className="bar"><i style={{ width: `${flow}%`, background: sector.color }} /></span>
                <span className="word">{flow > 80 ? '폭우' : flow > 65 ? '굵음' : '잔류'}</span>
              </button>
            ))}
          </div>

          <div className="legend-card">
            <Factory size={18} />
            <p>
              현재 한국 주식 섹터는 pykrx OHLCV 기반 실데이터를 사용합니다. 개인·기관·외국인 구분은 신뢰 가능한 수급 데이터가 확보될 때까지 제외했습니다.
            </p>
          </div>
        </aside>
      </section>
    </main>
  )
}

export default App
