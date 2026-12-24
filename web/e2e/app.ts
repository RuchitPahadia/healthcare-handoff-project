// Starts the real app with demo data on a database of its own, and signs people in.
import { spawn, spawnSync, type ChildProcess } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import type { BrowserContext, Page } from '@playwright/test'

// Another checkout can be photographed with the same scripts: APP_DIR=<its folder>.
const ROOT = resolve(process.env.APP_DIR ?? join(import.meta.dirname, '..', '..'))
const PORT = Number(process.env.E2E_PORT ?? 8123)

export type Person = 'admin' | 'doctor1' | 'doctor2' | 'nurse' | 'intern'

interface Session {
  token: string
  user: { id: string; email: string }
}

export interface App {
  url: string
  /** Sign this browser context in, as the login page would. */
  signIn: (context: BrowserContext, who: Person) => Promise<Session>
  password: (who: Person) => string
  /** A request to the API as this person. */
  api: (who: Person, method: string, path: string, body?: object) => Promise<unknown>
  /** Read from or write to the database behind the server's back. */
  sql: (query: string, ...values: (string | number)[]) => Record<string, unknown>[]
  stop: () => void
}

function python() {
  const found = [
    process.env.PYTHON,
    join(ROOT, '.venv', 'Scripts', 'python.exe'),
    join(ROOT, '.venv', 'bin', 'python'),
  ].find((path) => path && existsSync(path))
  if (!found) throw new Error('No .venv in the project folder. See "Run it" in the README.')
  return found
}

/** On Windows the server is a child of the .venv launcher: end both. */
function end(child: ChildProcess) {
  if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'])
  else child.kill()
}

export async function startApp(): Promise<App> {
  const folder = mkdtempSync(join(tmpdir(), 'handoff-e2e-'))
  const file = join(folder, 'e2e.db')
  const child = spawn(python(), ['main.py', '--demo', '--port', String(PORT)], {
    cwd: ROOT,
    env: {
      ...process.env,
      DATABASE_URL: `sqlite:///${file.replaceAll('\\', '/')}`,
      SECRET_KEY: randomBytes(32).toString('hex'),
      PYTHONUNBUFFERED: '1',
    },
  })
  let output = ''
  await new Promise<void>((ready, failed) => {
    const read = (chunk: Buffer) => {
      output += chunk
      if (output.includes('Uvicorn running')) ready()
    }
    child.stdout.on('data', read)
    child.stderr.on('data', read)
    child.on('exit', () => failed(new Error(`The app did not start:\n${output}`)))
  })

  const url = `http://127.0.0.1:${PORT}`
  const passwords = new Map(
    [...output.matchAll(/demo\.(\w+)@example\.com\s+\w+\s+(\S+)/g)].map((m) => [m[1], m[2]]),
  )
  const sessions = new Map<Person, Session>()
  const send = async (method: string, path: string, body?: object, token?: string) => {
    const response = await fetch(`${url}/api${path}`, {
      method,
      headers: {
        'Content-Type': 'application/json',
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body && JSON.stringify(body),
    })
    const answer = await response.json()
    if (!response.ok) throw new Error(`${method} ${path}: ${JSON.stringify(answer)}`)
    return answer
  }
  const password = (who: Person) => passwords.get(who)!
  const session = async (who: Person) => {
    if (!sessions.has(who)) {
      const email = `demo.${who}@example.com`
      const answer = await send('POST', '/auth/login', { email, password: password(who) })
      sessions.set(who, { token: answer.access_token, user: answer.user })
    }
    return sessions.get(who)!
  }

  return {
    url,
    password,
    signIn: async (context, who) => {
      const it = await session(who)
      await context.addInitScript(({ token, user }) => {
        localStorage.setItem('token', token)
        localStorage.setItem('user', JSON.stringify(user))
      }, it)
      return it
    },
    api: async (who, method, path, body) => send(method, path, body, (await session(who)).token),
    sql: (query, ...values) => {
      const db = new DatabaseSync(file)
      try {
        return db.prepare(query).all(...values) as Record<string, unknown>[]
      } finally {
        db.close()
      }
    },
    stop: () => {
      child.removeAllListeners('exit')
      end(child)
      rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 })
    },
  }
}

export interface DemoHandoff {
  id: string
  status: string
  patient_id: string
  patient_name: string
  diagnosis_summary: string
}

/** The demo handoffs by status: the demo data has one of each. */
export async function demoHandoffs(app: App): Promise<Record<string, DemoHandoff>> {
  const { items } = (await app.api('admin', 'GET', '/handoffs?limit=100')) as {
    items: DemoHandoff[]
  }
  return Object.fromEntries(items.map((h) => [h.status, h]))
}

/** The right answer to the question on screen, read from the database. */
export function rightAnswer(app: App, prompt: string): string {
  const [row] = app.sql(
    `SELECT q.options, q.correct_option_id AS id FROM receiver_check_questions q
     JOIN receiver_checks c ON c.id = q.check_id
     WHERE c.status = 'OPEN' AND q.prompt = ? AND q.answered_at IS NULL`,
    prompt,
  )
  const options = JSON.parse(row.options as string) as { id: string; text: string }[]
  return options.find((o) => o.id === row.id)!.text
}

/** The page has settled: what it loads is there. */
export const settled = async (page: Page) => {
  await page.waitForLoadState('networkidle')
  await page.evaluate(() => document.fonts.ready)
}
