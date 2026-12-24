// What is kept between visits, the two keys, and printing by those who may.
import { expect, test, type Page } from '@playwright/test'
import { demoHandoffs, settled, startApp, type App, type DemoHandoff } from './app'

let app: App
let demo: Record<string, DemoHandoff>

test.beforeAll(async () => {
  test.setTimeout(180_000)
  app = await startApp()
  demo = await demoHandoffs(app)
})
test.afterAll(() => app?.stop())

const look = (page: Page) =>
  page.evaluate(() => {
    const page = getComputedStyle(document.body)
    const row = document.querySelector('.row')
    return {
      background: page.backgroundColor,
      text: parseFloat(getComputedStyle(document.documentElement).fontSize),
      row: row ? parseFloat(getComputedStyle(row).paddingTop) : null,
    }
  })

test('theme, text size and row height are kept, in every tab and after a reload', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs`)
  await expect(page.locator('.row').first()).toBeVisible()
  const before = await look(page)

  await page.goto(`${app.url}/settings`)
  await page.getByRole('radio', { name: 'Dark' }).check()
  await page.getByRole('radio', { name: 'Large' }).check()
  await page.getByRole('radio', { name: 'Compact' }).check()

  const other = await context.newPage()
  for (const tab of [page, other]) {
    await tab.goto(`${app.url}/handoffs`)
    await expect(tab.locator('.row').first()).toBeVisible()
    const after = await look(tab)
    expect(after.background).not.toBe(before.background)
    expect(after.text).toBeGreaterThan(before.text)
    // Measured against the text, which has grown too.
    expect(after.row! / after.text).toBeLessThan(before.row! / before.text)
  }

  await page.goto(`${app.url}/settings`)
  for (const name of ['Dark', 'Large', 'Compact'])
    await expect(page.getByRole('radio', { name })).toBeChecked()
  // The session and these three: nothing else may be kept in the browser.
  const kept = await page.evaluate(() => [Object.keys(localStorage).sort(), sessionStorage.length])
  expect(kept).toEqual([['look:rows', 'look:text', 'look:theme', 'token', 'user'], 0])
})

test('"/" goes to the search box and "?" shows the keys, but not while typing', async ({
  page,
  context,
}) => {
  await app.signIn(context, 'doctor1')
  await page.goto(`${app.url}/handoffs`)
  await settled(page)
  const search = page.getByRole('searchbox')
  const help = page.getByRole('dialog', { name: 'Keyboard shortcuts' })

  await page.keyboard.press('/')
  await expect(search).toBeFocused()
  await expect(search).toHaveValue('')
  await page.keyboard.type('a/?')
  await expect(search).toHaveValue('a/?')
  await expect(help).toBeHidden()

  await search.fill('')
  await search.blur()
  await page.keyboard.press('?')
  await expect(help).toBeVisible()
  await page.keyboard.press('/')
  await expect(help).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(help).toBeHidden()

  // A page without a search box: the key does nothing.
  await page.goto(`${app.url}/settings`)
  await settled(page)
  await page.keyboard.press('/')
  await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible()
  await expect(page.locator('input:focus')).toHaveCount(0)
})

/** The page as paper would show it. */
async function onPaper(page: Page, path: string) {
  await page.goto(app.url + path)
  await settled(page)
  await page.emulateMedia({ media: 'print' })
  const text = await page.locator('body').innerText()
  await page.emulateMedia({ media: 'screen' })
  return text
}

test('the sender prints at any time, the receiver after accepting', async ({ browser }) => {
  const sent = demo.PENDING_REVIEW
  const accepted = demo.ACCEPTED
  const open = async (who: 'doctor1' | 'doctor2') => {
    const context = await browser.newContext()
    await app.signIn(context, who)
    return context.newPage()
  }
  const [sender, receiver] = [await open('doctor1'), await open('doctor2')]

  expect(await onPaper(sender, `/handoffs/${sent.id}`)).toContain(sent.diagnosis_summary)
  const refused = await onPaper(receiver, `/handoffs/${sent.id}`)
  expect(refused).toContain('Printing is possible after you have accepted this handoff.')
  expect(refused).not.toContain(sent.diagnosis_summary)
  await expect(receiver.getByRole('button', { name: 'Print' })).toHaveCount(0)

  const paper = await onPaper(receiver, `/handoffs/${accepted.id}`)
  expect(paper).toContain(accepted.diagnosis_summary)
  expect(paper).toContain('Synthetic data. Research prototype, not for clinical use.')
  // The button opens the browser's own dialog, once.
  await receiver.evaluate(() => {
    const seen = window as unknown as { prints: number }
    seen.prints = 0
    window.print = () => void seen.prints++
  })
  await receiver.getByRole('button', { name: 'Print' }).click()
  expect(await receiver.evaluate(() => (window as unknown as { prints: number }).prints)).toBe(1)
})
