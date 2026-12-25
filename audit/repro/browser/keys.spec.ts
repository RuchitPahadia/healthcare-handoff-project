// Audit, part G: the whole app with the keyboard alone, at phone size and in the dark theme for
// the receiver. No click, no fill, no focus() anywhere.
import { expect, test, type Page } from '@playwright/test'
import { inHours } from './make'
import { openQuestion, question, settled, startApp, enter, type App } from './app'

let app: App
test.beforeAll(async () => { test.setTimeout(180_000); app = await startApp() })
test.afterAll(() => app?.stop())
const OUT = process.env.AUDIT_OUT!

const here = (page: Page) => page.evaluate(() => {
  const el = document.activeElement as HTMLElement
  const box = el.getBoundingClientRect()
  const style = getComputedStyle(el)
  return {
    name: `${el.tagName} ${(el.getAttribute('aria-label') ?? (el as HTMLInputElement).labels?.[0]?.textContent ?? el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 60)}`,
    ring: style.outlineStyle !== 'none' && parseFloat(style.outlineWidth) >= 2 || style.boxShadow !== 'none',
    onScreen: box.bottom > 0 && box.top < innerHeight && box.right > 0 && box.left < innerWidth,
    covered: (() => {
      const x = Math.min(Math.max(box.left + box.width / 2, 1), innerWidth - 1), y = Math.min(Math.max(box.top + box.height / 2, 1), innerHeight - 1)
      const top = document.elementFromPoint(x, y)
      return !!top && top !== el && !el.contains(top) && !top.contains(el) && !(el as HTMLInputElement).labels?.length
    })(),
  }
})
const bad = new Set<string>()
async function tab(page: Page, to: RegExp, max = 90) {
  for (let n = 0; n < max; n++) {
    await page.keyboard.press('Tab')
    const at = await here(page)
    if (at.name.startsWith('BODY')) continue
    if (!at.ring) bad.add(`no focus ring: ${at.name}`)
    if (!at.onScreen) bad.add(`focus off screen: ${at.name}`)
    if (at.covered) bad.add(`focus covered: ${at.name}`)
    if (to.test(at.name)) return n + 1
  }
  throw new Error(`not reached with Tab: ${to}`)
}

test('sender and receiver with the keyboard alone', async ({ browser }) => {
  test.setTimeout(240_000)
  const sender = await (await browser.newContext({ viewport: { width: 1366, height: 768 } })).newPage()
  await sender.goto(app.url)
  await tab(sender, /^BUTTON Meera Iyer/)
  await sender.keyboard.press('Enter')
  await expect(sender.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
  await tab(sender, /^A Handoffs/)
  await sender.keyboard.press('Enter')
  await settled(sender)
  await tab(sender, /New handoff/)
  await sender.keyboard.press('Enter')
  await settled(sender)
  await sender.screenshot({ path: `${OUT}/new-handoff.png` })
  console.log('new handoff page, focus is on:', (await here(sender)).name)
  // the patient and the receiver are chosen in a search box
  await tab(sender, /patient/i)
  await sender.keyboard.type('Synthetic Patient Three', { delay: 15 })
  await settled(sender)
  await sender.screenshot({ path: `${OUT}/patient-search.png` })
  console.log('after typing the patient:', (await here(sender)).name)
  for (let n = 0; n < 3; n++) { await sender.keyboard.press('Tab'); console.log('  Tab ->', (await here(sender)).name) }

  // receiver: phone size, dark
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: 'dark' })
  const page = await context.newPage()
  await page.goto(app.url)
  await tab(page, /^BUTTON Rohan Kapadia/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Needs you now' })).toBeVisible()
  await tab(page, /^A Read handoff for Synthetic Patient Two/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Start the check' })).toBeVisible()
  await settled(page)
  for (const task of ['wound dressing', 'full blood count']) {
    for (;;) { await tab(page, /^BUTTON Accept$/); if (await page.evaluate((t) => document.activeElement!.closest('[role=group]')?.getAttribute('aria-label')?.includes(t) || document.activeElement!.closest('li, article, section')?.textContent?.includes(t), task)) break }
    await page.keyboard.press('Enter')
    await settled(page)
  }
  await expect(page.getByText('All decided')).toBeVisible()
  await page.screenshot({ path: `${OUT}/phone-dark-decided.png`, fullPage: true })
  await tab(page, /^BUTTON Start the check/, 150)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Submit answer' })).toBeVisible()
  for (let n = 0; n < 6 && !(await page.getByText('Check passed').isVisible()); n++) {
    const asked = openQuestion(app, await question(page).innerText())
    if (asked.type === 'CHOICE') {
      await page.keyboard.press(String(asked.options.findIndex((o) => o.id === asked.body.option_id) + 1))
      await page.keyboard.press('Enter')
    } else if (asked.type === 'NAME') await enter(page, asked.body)
    else if (asked.type === 'DOSE') {
      await page.keyboard.type(asked.body.amount)
      await tab(page, /mg|INPUT/)
      for (let k = 0; k < 9 && !(await page.getByRole('radio', { name: asked.body.unit, exact: true }).isChecked()); k++) await page.keyboard.press(k ? 'ArrowRight' : 'Space')
      await page.keyboard.press('Enter')
    } else await enter(page, asked.body) // the date field differs from system to system
    await expect(question(page)).not.toHaveText(asked.prompt)
    console.log('answered with keys:', asked.type)
  }
  await page.screenshot({ path: `${OUT}/phone-dark-passed.png` })
  await tab(page, /Go to the handoff to accept/)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Accept handoff' })).toBeVisible()
  await settled(page)
  await tab(page, /^BUTTON Accept handoff/, 150)
  await page.keyboard.press('Enter')
  await expect(page.getByText('Responsible now, since')).toBeVisible()
  await page.waitForTimeout(900)
  await page.screenshot({ path: `${OUT}/phone-dark-accepted.png` })
  void inHours
  console.log('problems with the focus:', bad.size ? [...bad].join('\n  ') : 'none')
})
