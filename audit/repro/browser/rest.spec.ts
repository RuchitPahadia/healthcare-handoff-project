// Audit, part G: settings, shortcuts, printing, two tabs, sign-out, long text. Prints only.
import { expect, test, type Page } from '@playwright/test'
import { demoHandoffs, settled, startApp, checkIsOpen, type App } from './app'
import { sentHandoff, checkAndAccept } from './make'

let app: App
test.beforeAll(async () => { test.setTimeout(180_000); app = await startApp() })
test.afterAll(() => app?.stop())
const say = (what: string, value: unknown) => console.log(`${what}: ${JSON.stringify(value)}`)
const look = (page: Page) => page.evaluate(() => ({ ...document.documentElement.dataset, bg: getComputedStyle(document.body).backgroundColor, size: getComputedStyle(document.body).fontSize, row: Math.round(document.querySelector('.row')?.getBoundingClientRect().height ?? 0) }))
const storage = (page: Page) => page.evaluate(() => ({ local: Object.keys(localStorage).sort(), session: Object.keys(sessionStorage) }))

test('settings, shortcuts, printing', async ({ browser }) => {
  test.setTimeout(200_000)
  const demo = await demoHandoffs(app)
  const context = await browser.newContext({ timezoneId: 'Asia/Kolkata', viewport: { width: 1366, height: 768 } })
  const page = await context.newPage()
  await page.goto(app.url)
  await page.getByRole('button', { name: /^Rohan Kapadia/ }).click()
  await settled(page)
  // settings
  await page.goto(`${app.url}/handoffs`); await settled(page)
  say('before', await look(page))
  const other = await context.newPage(); await other.goto(`${app.url}/handoffs`); await settled(other)
  await page.goto(`${app.url}/settings`)
  await page.getByLabel('Dark').check(); await page.getByLabel('Compact').check()
  await page.goto(`${app.url}/handoffs`); await settled(page)
  say('after choosing dark, large, compact', await look(page))
  say('the other open tab', await look(other))
  await page.screenshot({ path: `${process.env.AUDIT_OUT}/compact.png` })
  say('compact row heights', await page.evaluate(() => [...document.querySelectorAll('.row')].map((r) => Math.round(r.getBoundingClientRect().height))))
  await page.reload(); await settled(page)
  say('after reload', await look(page))
  say('stored', await storage(page))
  await page.evaluate(() => localStorage.setItem('look:theme', '"><img src=x onerror=alert(1)>')); await page.reload(); await settled(page)
  say('with rubbish stored as theme', await look(page))
  await page.evaluate(() => localStorage.setItem('look:theme', 'dark'))
  // shortcuts
  await page.reload(); await settled(page)
  await page.keyboard.press('?'); say('? opens help', await page.getByRole('dialog').isVisible()); say('help says', (await page.getByRole('dialog').innerText()).replace(/\n+/g, ' | '))
  await page.keyboard.press('Escape'); say('Escape closes it', !(await page.getByRole('dialog').isVisible()))
  await page.keyboard.press('/'); say('/ goes to', await page.evaluate(() => (document.activeElement as HTMLInputElement).labels?.[0]?.textContent ?? document.activeElement!.tagName))
  await page.keyboard.type('a?/b'); say('typed in the search box, dialog open', [await page.getByRole('searchbox').inputValue(), await page.getByRole('dialog').isVisible()])
  // printing
  const paper = async (path: string) => { await page.goto(app.url + path); await settled(page); await page.emulateMedia({ media: 'print' }); const t = await page.locator('body').innerText(); await page.emulateMedia({ media: 'screen' }); return t }
  const pending = `/handoffs/${demo.PENDING_REVIEW.id}`
  const before = await paper(pending)
  say('receiver, not accepted, prints', before.slice(0, 160)); say('  has content', /Metronidazole|appendic/i.test(before))
  say('  print button shown', await page.getByRole('button', { name: 'Print' }).isVisible())
  await page.getByRole('button', { name: 'Start the check' }).click(); await checkIsOpen(page)
  await page.emulateMedia({ media: 'print' }); say('during the check prints', (await page.locator('body').innerText()).trim()); await page.emulateMedia({ media: 'screen' })
  await page.goBack(); await settled(page); say('Back during the check lands on', new URL(page.url()).pathname.replace(/[0-9a-f-]{36}/, 'ID'))
  await page.keyboard.press('?'); say('shortcut help on that page', await page.getByRole('dialog').isVisible()); await page.keyboard.press('Escape')
  app.sql("UPDATE receiver_checks SET status = 'VOID' WHERE status = 'OPEN'")
  const { items } = (await app.api('doctor2', 'GET', `${pending}/items`)) as { items: { id: string }[] }
  for (const item of items) await app.api('doctor2', 'POST', `${pending}/items/${item.id}/decision`, { decision: 'ACCEPT' })
  await checkAndAccept(app, 'doctor2', demo.PENDING_REVIEW.id)
  const after = await paper(pending)
  say('receiver, accepted, has content on paper', /Metronidazole/.test(after)); say('  navigation on paper', /Missed facts|Log out/.test(after)); say('  buttons on paper', /Complete handoff|Ask about this/.test(after))
  await page.emulateMedia({ media: 'print', colorScheme: 'dark' })
  say('  dark theme on paper', await page.evaluate(() => { const s = getComputedStyle(document.querySelector('h2')!); return [getComputedStyle(document.body).backgroundColor, s.color] }))
  await page.pdf({ path: `${process.env.AUDIT_OUT}/accepted.pdf`, format: 'A4' }).catch((e) => say('pdf', String(e).slice(0, 80)))
  await page.emulateMedia({ media: 'screen', colorScheme: null })
  // hostile and long text
  const nasty = '<img src=x onerror="window.hit=1"><script>window.hit=1</script> javascript:alert(1) ' + 'Long'.repeat(60)
  const id = await sentHandoff(app, 'doctor1', 'doctor2', { diagnosis_summary: nasty, facts: [{ kind: 'CONTINGENCY', payload: { condition: '<b>bold</b> ' + 'x'.repeat(150), action: '{{7*7}} ${7*7} "quotes" \'single\'' } }], tasks: [{ title: '<svg onload=window.hit=1>', item_type: 'OTHER' }] })
  for (const width of [1366, 360]) {
    await page.setViewportSize({ width, height: 800 })
    for (const path of [`/handoffs/${id}`, '/handoffs', '/', '/tasks']) {
      await page.goto(app.url + path); await settled(page)
      say(`${path.replace(id, 'ID')} at ${width}`, await page.evaluate(() => ({ hit: (window as never as { hit?: number }).hit ?? null, sideways: document.documentElement.scrollWidth - innerWidth, images: document.querySelectorAll('main img').length })))
    }
  }
  await page.goto(`${app.url}/handoffs/${id}`); await settled(page); await page.screenshot({ path: `${process.env.AUDIT_OUT}/long-360.png`, fullPage: true })
  // sign out in one tab
  await other.goto(`${app.url}/handoffs`); await settled(other)
  await page.setViewportSize({ width: 1366, height: 800 }); await page.goto(app.url); await page.getByRole('button', { name: 'Log out' }).click()
  await expect(page.getByRole('heading', { name: 'Log in' })).toBeVisible()
  await other.waitForTimeout(700)
  say('other tab after signing out', new URL(other.url()).pathname); say('stored after signing out', await storage(page))
  await page.goBack(); await page.waitForTimeout(500); say('Back after signing out shows', [new URL(page.url()).pathname, /Synthetic Patient/.test(await page.locator('body').innerText())])
})
