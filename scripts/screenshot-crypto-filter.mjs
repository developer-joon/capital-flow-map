import { chromium } from 'playwright'

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 })
await page.goto('http://127.0.0.1:5173/', { waitUntil: 'networkidle' })
await page.waitForTimeout(1200)
await page.getByRole('button', { name: /크립토/i }).click()
await page.waitForTimeout(900)
const nodeCount = await page.locator('.sector-node').count()
const labels = await page.locator('.sector-node .node-label strong').evaluateAll((nodes) => nodes.map((node) => node.textContent))
await page.screenshot({ path: '/tmp/capital-flow-map-crypto-filter.png', fullPage: false })
await browser.close()
console.log(JSON.stringify({ nodeCount, labels }))
