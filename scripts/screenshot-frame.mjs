import { chromium } from 'playwright'

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 })
await page.goto('http://127.0.0.1:5173/?frame=1', { waitUntil: 'networkidle' })
await page.waitForTimeout(1800)
await page.screenshot({ path: '/tmp/capital-flow-map-score-model-frame.png', fullPage: false })
await browser.close()
