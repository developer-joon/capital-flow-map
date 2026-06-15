import { chromium } from 'playwright'

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 })
await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
await page.getByRole('button', { name: '부동산 Slow data' }).click()
await page.waitForTimeout(700)
const realestate = await page.locator('.sector-node').count()
const labels = await page.locator('.sector-node .node-label').evaluateAll((nodes) => nodes.map((node) => node.textContent?.trim()))
const qualityBadge = await page.locator('.quality-badge').innerText()
const sourceCard = await page.locator('.source-quality-card').innerText()
const source = await page.evaluate(async () => {
  const response = await fetch('/data/capital-flow-latest.json')
  const payload = await response.json()
  const snapshot = payload.snapshots.find((item) => item.sectorId === 'realestate')
  return { source: payload.source, marketPressure: snapshot?.sourceQuality?.marketPressure, narrative: snapshot?.narrative }
})
await page.screenshot({ path: '/tmp/capital-flow-map-realestate-filter.png', fullPage: false })
await browser.close()
console.log(JSON.stringify({ realestate, labels, qualityBadge, sourceCard, source }))
