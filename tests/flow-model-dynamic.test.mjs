import assert from 'node:assert/strict'
import { buildDisplaySectorFlows, classifyDataQuality } from '../src/flowModel.ts'

const snapshot = (sectorId, tradedValueScore) => ({
  sectorId,
  tradedValueScore,
  priceMomentumScore: tradedValueScore,
  netBuyScore: { retail: tradedValueScore, institution: tradedValueScore, foreign: tradedValueScore },
  volatilityHeat: 0,
  liquidityTrend: tradedValueScore,
  narrative: `${sectorId} narrative`,
})

const dataset = {
  updatedAt: '2026-06-14T10:00:00+09:00',
  source: 'unit-test',
  displayPolicy: {
    maxNodes: 4,
    selection: {
      topInflow: 2,
      topOutflow: 1,
      pinned: ['crypto'],
    },
  },
  nodeMetadata: [
    { id: 'semiconductor', label: '반도체', assetClass: 'equity', group: '국내 주식', subtitle: 'AI · HBM', status: 'live' },
    { id: 'crypto', label: '코인', assetClass: 'crypto', group: '크립토', status: 'live' },
    { id: 'shipbuilding', label: '조선', assetClass: 'equity', group: '국내 주식', status: 'live' },
    { id: 'gold', label: '금', assetClass: 'commodity', group: '안전자산', status: 'live' },
    { id: 'bio', label: '바이오', assetClass: 'equity', group: '국내 주식', status: 'live' },
  ],
  snapshots: [
    snapshot('semiconductor', 91),
    snapshot('crypto', 48),
    snapshot('shipbuilding', 88),
    snapshot('gold', 18),
    snapshot('bio', 72),
  ],
}

const flows = buildDisplaySectorFlows('all', '1D', dataset)
const ids = flows.map((flow) => flow.sector.id)

assert.equal(flows.length, 4)
assert.deepEqual(new Set(ids), new Set(['semiconductor', 'shipbuilding', 'crypto', 'gold']))
assert.equal(flows.find((flow) => flow.sector.id === 'shipbuilding').sector.name, '조선')
assert.equal(flows.find((flow) => flow.sector.id === 'shipbuilding').sector.subtitle, '국내 주식')
assert.ok(flows.every((flow) => flow.sector.x >= 10 && flow.sector.x <= 90))
assert.ok(flows.every((flow) => flow.sector.y >= 28 && flow.sector.y <= 68))

const krEquityFlows = buildDisplaySectorFlows('all', '1D', dataset, 'kr-equity')
assert.deepEqual(new Set(krEquityFlows.map((flow) => flow.sector.id)), new Set(['semiconductor', 'shipbuilding', 'bio']))
assert.ok(krEquityFlows.every((flow) => flow.sector.subtitle === '국내 주식' || flow.sector.id === 'semiconductor'))

const cryptoFlows = buildDisplaySectorFlows('all', '1D', dataset, 'crypto')
assert.deepEqual(cryptoFlows.map((flow) => flow.sector.id), ['crypto'])

const commodityFlows = buildDisplaySectorFlows('all', '1D', dataset, 'commodity')
assert.deepEqual(commodityFlows.map((flow) => flow.sector.id), ['gold'])

assert.deepEqual(classifyDataQuality({ marketPressure: 'pykrx_ohlcv_market_pressure' }), {
  level: 'high',
  label: '실데이터',
  caption: '거래소/시장 원천 데이터',
})
assert.deepEqual(classifyDataQuality({ marketPressure: 'yahoo_realestate_market_proxy' }), {
  level: 'medium-low',
  label: '시장 proxy',
  caption: '상장시장 기반 추정치',
})
assert.deepEqual(classifyDataQuality({ marketPressure: 'manual_csv_realestate_indicators' }), {
  level: 'low',
  label: '수동 fallback',
  caption: 'CSV/수동 입력값',
})

console.log('dynamic flow selection ok')
