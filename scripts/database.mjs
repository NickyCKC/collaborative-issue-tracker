// Development-only PostgreSQL. No Windows service or global installation.
import EmbeddedPostgres from 'embedded-postgres'
import { randomBytes } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

const local = resolve(import.meta.dirname, '../.local')
mkdirSync(local, { recursive: true })
const settingsPath = resolve(local, 'database.json')
const databaseDir = resolve(local, 'postgres')
if (!existsSync(settingsPath)) {
  if (existsSync(resolve(databaseDir, 'PG_VERSION'))) {
    throw new Error('Existing database has no credentials file. Restore .local/database.json.')
  }
  writeFileSync(settingsPath, JSON.stringify({ user: 'tracker', password: randomBytes(24).toString('hex'), port: 55432 }), { mode: 0o600 })
}
const settings = JSON.parse(readFileSync(settingsPath, 'utf8'))
const pg = new EmbeddedPostgres({
  ...settings,
  databaseDir,
  persistent: true,
  authMethod: 'scram-sha-256',
  initdbFlags: ['--encoding=UTF8', '--locale=C'],
  postgresFlags: ['-h', '127.0.0.1'],
  onLog: () => {},
  onError: (message) => console.error(String(message)),
})

let stopping = false
async function stop() {
  if (stopping) return
  stopping = true
  await pg.stop()
  process.exit(0)
}

try {
  if (!existsSync(resolve(databaseDir, 'PG_VERSION'))) await pg.initialise()
  await pg.start()
  const client = pg.getPgClient()
  await client.connect()
  try {
    for (const name of ['issue_tracker', 'issue_tracker_test']) {
      const result = await client.query('SELECT 1 FROM pg_database WHERE datname = $1', [name])
      if (!result.rowCount) await client.query(`CREATE DATABASE ${name}`)
    }
  } finally {
    await client.end()
  }
  console.log('PostgreSQL ready at 127.0.0.1:55432. Keep this terminal open; Ctrl+C stops it.')
  process.on('SIGINT', stop)
  process.on('SIGTERM', stop)
  process.stdin.resume()
} catch (error) {
  console.error(error.message)
  process.exitCode = 1
  try { await pg.stop() } catch { /* Startup may have failed before a process existed. */ }
}
