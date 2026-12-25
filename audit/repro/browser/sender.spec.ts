// Audit, part G: a sender writes a new handoff and sends it, with the keyboard alone.
import { expect, test, type Page } from '@playwright/test'
import { settled, startApp, type App } from './app'

let app: App
test.beforeAll(async () => { test.setTimeout(180_000); app = await startApp() })
test.afterAll(() => app?.stop())

const name = (page: Page) => page.evaluate(() => {
  const el = document.activeElement as HTMLInputElement
  return `${el.tagName}${el.type ? `[${el.type}]` : ''} ${(el.getAttribute('aria-label') ?? el.labels?.[0]?.textContent ?? el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 70)}`
})
const trail: string[] = []
async function tab(page: Page, to: RegExp, max = 60) {
  for (let n = 0; n < max; n++) {
    await page.keyboard.press('Tab')
    const at = await name(page)
    trail.push(at)
    if (to.test(at)) return
  }
  throw new Error(`not reached: ${to}. Last: ${trail.slice(-max).join(' > ')}`)
}

for (const [width, height] of [[1366, 768], [390, 844]]) {
  test(`writes and sends at ${width} px`, async ({ browser }) => {
    test.setTimeout(100_000)
    const page = await (await browser.newContext({ viewport: { width, height }, timezoneId: 'Asia/Kolkata' })).newPage()
    page.setDefaultTimeout(8000)
    await page.goto(app.url)
    await tab(page, /Meera Iyer/)
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
    await page.goto(`${app.url}/handoffs/new`)
    await settled(page)
    await tab(page, /SELECT.* Patient/)
    await page.keyboard.type('Synthetic Patient Three', { delay: 10 })
    await tab(page, /Search receiver/)
    await page.keyboard.type('Lata', { delay: 10 })
    await page.waitForTimeout(700)
    await tab(page, /SELECT.* Receiver/)
    await page.keyboard.type('Lata', { delay: 10 })
    await tab(page, /radio/)
    await page.keyboard.press('ArrowRight')
    await tab(page, /TEXTAREA.*Diagnosis summary/)
    await page.keyboard.type('Settled after a fall, no fracture.')
    await tab(page, /Follow-up deadline/)
    await page.keyboard.type('12122027')
    await page.keyboard.type('0900AM')
    await tab(page, /BUTTON.*Create draft/)
    console.log('button that makes the draft:', await name(page))
    await page.keyboard.press('Enter')
    await page.waitForTimeout(1200)
    if (page.url().endsWith('/new')) {
      console.log('not made. Invalid fields:', await page.evaluate(() => [...document.querySelectorAll('input, select, textarea')].filter((e) => !(e as HTMLInputElement).checkValidity()).map((e) => `${(e as HTMLInputElement).labels?.[0]?.textContent}="${(e as HTMLInputElement).value}": ${(e as HTMLInputElement).validationMessage}`)), 'focus:', await name(page), 'alerts:', await page.getByRole('alert').allInnerTexts())
      return
    }
    await settled(page)
    console.log('focus after making the draft:', await name(page))
    console.log('says:', (await page.getByText(/before sending|Nothing stops|Check \d|Fix \d/).allInnerTexts()).slice(0, 3))
    await page.screenshot({ path: `${process.env.AUDIT_OUT}/draft-${width}.png`, fullPage: true })
    trail.length = 0
    await tab(page, /radio.*No known|No known.*|SELECT.*[Aa]llerg/, 80)
    console.log('allergy control:', await name(page))
    if ((await name(page)).startsWith('SELECT')) await page.keyboard.type('No known', { delay: 10 }); else await page.keyboard.press('Space')
    await tab(page, /BUTTON.*Add medication/)
    await page.keyboard.press('Enter')
    console.log('focus after Add medication:', await name(page))
    if (!/drug|medic/i.test(await name(page))) await tab(page, /drug|Medicine|Medication name/i)
    await page.keyboard.type('Paracetamol')
    await page.waitForTimeout(1500)
    await settled(page)
    console.log('says now:', (await page.getByText(/before sending|Nothing stops|Check \d|Fix \d/).allInnerTexts()).slice(0, 3))
    await page.screenshot({ path: `${process.env.AUDIT_OUT}/draft-filled-${width}.png`, fullPage: true })
    trail.length = 0
    await tab(page, /BUTTON.*Send for review/, 120).catch(() => undefined)
    console.log('way from there to the end:', trail.join(' > ').slice(0, 1300))
  })
}
