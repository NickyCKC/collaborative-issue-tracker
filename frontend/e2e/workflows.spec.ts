import { test, expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'
import { randomUUID } from 'node:crypto'
import { join } from 'node:path'
import { writeFileSync } from 'node:fs'

const demo = JSON.parse(process.env.E2E_DEMO!)
const password = process.env.E2E_PASSWORD!
const baseURL = process.env.E2E_BASE_URL!

async function login(page: Page, role: 'owner' | 'member' = 'owner') {
  const response = await page.request.post('/api/auth/login', { data: { username: demo[`${role}_username`], password } })
  expect(response.status()).toBe(200)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Customer portal', exact: true })).toBeVisible()
}

async function create(page: Page, title: string) {
  const auth = await (await page.request.get('/api/auth/me')).json()
  const result = await page.request.post(`/api/projects/${demo.project_id}/issues`, {
    headers: { 'X-CSRF-Token': auth.csrf_token, 'Idempotency-Key': randomUUID() },
    data: { title, priority: 'high', assignee_id: demo.member_id },
  })
  expect(result.status()).toBe(201)
  return result.json()
}

async function openIssue(page: Page, title: string) {
  await page.getByLabel('Search issues').fill(title)
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByRole('button', { name: `Open issue ${title}`, exact: true }).click()
}

test('register, save a code, recover and replace the recovery code', async ({ page }) => {
  const username = 'browser_' + randomUUID().slice(0, 8)
  await page.goto('/')
  const loginAccessibility = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  expect(loginAccessibility.violations.map(item => item.id)).toEqual([])
  await page.getByRole('button', { name: 'New here? Create an account' }).click()
  await page.getByLabel('Username', { exact: true }).fill(username)
  await page.getByLabel('Password', { exact: true }).fill(password)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  const dialog = page.getByRole('dialog', { name: 'Save your recovery code' })
  await expect(dialog).toBeVisible()
  const recoveryAccessibility = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  expect(recoveryAccessibility.violations.map(item => item.id)).toEqual([])
  const code = await dialog.getByLabel('Recovery code', { exact: true }).inputValue()
  expect(code).toHaveLength(43)
  await dialog.getByRole('button', { name: 'I saved my code' }).click()
  await page.getByRole('button', { name: 'Sign out', exact: true }).click()
  await page.getByRole('button', { name: 'Forgot password? Use recovery code' }).click()
  await page.getByLabel('Username', { exact: true }).fill(username)
  await page.getByLabel('Saved recovery code').fill(code)
  await page.getByLabel('New password').fill(password + 'x')
  await page.getByRole('button', { name: 'Reset password' }).click()
  await expect(dialog).toBeVisible()
  expect(await dialog.getByLabel('Recovery code', { exact: true }).inputValue()).not.toBe(code)
  await dialog.getByRole('button', { name: 'I saved my code' }).click()
  await page.getByRole('button', { name: 'Recovery code', exact: true }).click()
  await page.getByLabel('Current password').fill(password + 'x')
  await page.getByRole('button', { name: 'Generate replacement code' }).click()
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'I saved my code' }).click()
})

test('cursor pages, combined filters and board keep project scope', async ({ page }) => {
  await login(page)
  await expect(page.getByRole('button', { name: /^Open issue / })).toHaveCount(20)
  await page.getByRole('button', { name: 'Next page', exact: true }).click()
  await expect(page.getByText('Page 2', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: /^Open issue / })).toHaveCount(4)
  await expect(page.getByRole('button', { name: 'Next page', exact: true })).toBeDisabled()
  await page.getByRole('button', { name: 'Previous page' }).click()
  await page.getByLabel('Search issues').fill('checkout')
  await page.getByRole('button', { name: 'Search', exact: true }).click()
  await page.getByLabel('Filter status').selectOption('todo')
  await page.getByLabel('Filter priority').selectOption('high')
  await page.getByLabel('Filter assignee').selectOption({ label: demo.member_username })
  await expect(page.getByRole('button', { name: /^Open issue / })).toHaveCount(1)
  await page.getByRole('button', { name: 'Board view' }).click()
  await expect(page.getByRole('region', { name: 'To do column' }).getByRole('button', { name: 'Open issue Handle expired checkout links' })).toBeVisible()
  await page.getByRole('navigation', { name: 'Projects', exact: true }).getByRole('button', { name: /Mobile checkout/ }).click()
  await expect(page.getByRole('heading', { name: 'Mobile checkout', exact: true })).toBeVisible()
  await expect(page.getByLabel('Search issues')).toHaveValue('')
  await expect(page.getByRole('button', { name: /^Open issue / })).toHaveCount(4)
})

test('stale edits preserve drafts and deletion uses the current record', async ({ page, browser }) => {
  const memberContext = await browser.newContext({ baseURL })
  try {
    const member = await memberContext.newPage()
    await login(page); await login(member, 'member')
    await expect(member.getByRole('button', { name: 'Edit project', exact: true })).toHaveCount(0)
    await expect(member.getByRole('button', { name: 'Notification delivery', exact: true })).toHaveCount(0)
    const title = 'Conflict ' + randomUUID().slice(0, 8)
    await create(page, title)
    await openIssue(page, title); await openIssue(member, title)
    await page.getByLabel('Issue title').fill(title + ' saved')
    await page.getByRole('button', { name: 'Save changes', exact: true }).click()
    await member.getByLabel('Issue title').fill(title + ' draft')
    await member.getByRole('button', { name: 'Save changes', exact: true }).click()
    await expect(member.getByRole('alert')).toContainText('This record changed')
    await expect(member.getByLabel('Issue title')).toHaveValue(title + ' draft')
    await member.getByRole('button', { name: 'Reload latest record (discard draft)' }).click()
    await expect(member.getByLabel('Issue title')).toHaveValue(title + ' saved')
    await member.getByRole('dialog').getByRole('combobox', { name: /^Status/ }).selectOption('done')
    await member.getByRole('dialog').getByRole('combobox', { name: /^Priority/ }).selectOption('low')
    await member.getByRole('button', { name: 'Save changes', exact: true }).click()
    await expect(member.getByRole('dialog')).toHaveCount(0)
    await page.getByRole('button', { name: 'Refresh results', exact: true }).click()
    await page.getByRole('button', { name: `Delete issue ${title} saved`, exact: true }).click()
    await page.getByRole('dialog').getByRole('button', { name: 'Delete', exact: true }).click()
    await expect(page.getByRole('button', { name: `Open issue ${title} saved`, exact: true })).toHaveCount(0)
  } finally { await memberContext.close() }
})

test('comments, assignment notifications, inbox opening and read status', async ({ page, browser }) => {
  const memberContext = await browser.newContext({ baseURL })
  try {
    const member = await memberContext.newPage()
    await login(page); await login(member, 'member')
    const title = 'Discussion ' + randomUUID().slice(0, 8)
    const issue = await create(page, title)
    await expect.poll(async () => (await (await member.request.get('/api/notifications')).json()).items.some((item: { issue_id: number; kind: string }) => item.issue_id === issue.id && item.kind === 'assignment')).toBeTruthy()
    await member.getByRole('button', { name: 'Notifications', exact: true }).click()
    await member.getByRole('button', { name: `Open issue ISS-${issue.id}`, exact: true }).click()
    await expect(member.getByLabel('Issue title')).toHaveValue(title)
    await openIssue(page, title)
    await page.getByLabel('New comment').fill('<b>Release review</b>')
    await page.getByRole('button', { name: 'Add comment', exact: true }).click()
    await expect(page.getByText('<b>Release review</b>', { exact: true })).toBeVisible()
    await member.getByRole('button', { name: 'Close dialog' }).click()
    await openIssue(member, title)
    await expect(member.getByText('<b>Release review</b>', { exact: true })).toBeVisible()
    await expect(member.getByRole('button', { name: /^Edit comment / })).toHaveCount(0)
    await member.getByLabel('New comment').fill('Member review completed')
    await member.getByRole('button', { name: 'Add comment', exact: true }).click()
    await member.getByRole('button', { name: /^Edit comment / }).click()
    await member.getByRole('textbox', { name: /^Edit comment/ }).fill('Member review revised')
    await member.getByRole('button', { name: 'Save comment', exact: true }).click()
    await member.getByRole('button', { name: /^Delete comment / }).click()
    await member.getByRole('button', { name: 'Confirm delete comment' }).click()
    await expect(member.getByText('Member review revised', { exact: true })).toHaveCount(0)
    await member.getByRole('button', { name: 'Close dialog' }).click()
    await member.getByRole('button', { name: 'Notifications', exact: true }).click()
    const notification = member.getByRole('listitem').filter({ hasText: `ISS-${issue.id}` }).filter({ hasText: 'assigned you' })
    await notification.getByRole('button', { name: /^Mark notification / }).click()
    await expect(notification.getByText('Read', { exact: true })).toBeVisible()
    await member.reload()
    await member.getByRole('button', { name: 'Notifications', exact: true }).click()
    await expect(notification.getByText('Read', { exact: true })).toBeVisible()
    await page.getByRole('button', { name: 'Close dialog' }).click()
    await page.getByRole('button', { name: 'Notification delivery', exact: true }).click()
    await expect(page.getByText('Attempts: 1 / 5', { exact: true }).first()).toBeVisible()
    const auth = await (await page.request.get('/api/auth/me')).json()
    const current = await (await page.request.get(`/api/projects/${demo.project_id}/issues/${issue.id}`)).json()
    expect((await page.request.delete(`/api/projects/${demo.project_id}/issues/${issue.id}`, {
      headers: { 'X-CSRF-Token': auth.csrf_token, 'If-Match': `"${current.version}"` },
    })).status()).toBe(204)
  } finally { await memberContext.close() }
})

test('desktop/mobile accessibility, overflow and keyboard dialog focus', async ({ page }) => {
  await login(page)
  const desktop = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  writeFileSync(join(process.env.E2E_ARTIFACTS!, 'axe-desktop.json'), JSON.stringify(desktop, null, 2))
  expect(desktop.violations.map(item => ({ id: item.id, targets: item.nodes.slice(0, 3).map(node => node.target) }))).toEqual([])
  await page.screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'desktop.png') })
  const trigger = page.getByRole('button', { name: '+ New issue', exact: true })
  await trigger.click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await dialog.getByRole('button', { name: 'Close dialog' }).focus()
  await page.keyboard.press('Shift+Tab')
  await expect(dialog.getByRole('button', { name: 'Create issue', exact: true })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(dialog.getByRole('button', { name: 'Close dialog' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(trigger).toBeFocused()
  for (const width of [320, 390, 561, 640, 850]) {
    await page.setViewportSize({ width, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
    const title = await page.locator('.issue-list .issue-copy strong').first().boundingBox()
    expect(title!.width, `Issue title space at ${width}px`).toBeGreaterThanOrEqual(140)
    const search = await page.getByRole('textbox', { name: 'Search issues' }).boundingBox()
    const submit = await page.getByRole('button', { name: 'Search', exact: true }).boundingBox()
    expect(submit!.y, `Search button below its input at ${width}px`).toBeGreaterThanOrEqual(search!.y + search!.height)
  }
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await page.locator('.issue-filters').screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'mobile-filters.png') })
  await page.locator('.issue-list li').first().screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'mobile-list-row.png') })
  await page.evaluate(() => window.scrollTo(0, 0))
  await page.screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'mobile.png') })
  await page.getByRole('button', { name: 'Board view' }).click()
  for (const width of [320, 390, 561, 640, 850, 851, 1024, 1440]) {
    await page.setViewportSize({ width, height: 844 })
    const readable = await page.locator('.board-card .issue-main').evaluateAll(buttons => buttons.every(button => {
      const [metadata, title, assignee] = Array.from(button.querySelector('.issue-copy')!.children).map(element => element.getBoundingClientRect())
      return title.width >= button.getBoundingClientRect().width * .8 && metadata.bottom <= title.top + 1 && title.bottom <= assignee.top + 1
    }))
    expect(readable, `Board card titles have their own full-width row at ${width}px`).toBeTruthy()
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  }
  await page.locator('.board-card').first().screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'desktop-board-card.png') })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.locator('.board').scrollIntoViewIfNeeded()
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  const mobile = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
  writeFileSync(join(process.env.E2E_ARTIFACTS!, 'axe-mobile.json'), JSON.stringify(mobile, null, 2))
  expect(mobile.violations.map(item => ({ id: item.id, targets: item.nodes.slice(0, 3).map(node => node.target) }))).toEqual([])
  await page.screenshot({ path: join(process.env.E2E_ARTIFACTS!, 'mobile-board.png') })
})
