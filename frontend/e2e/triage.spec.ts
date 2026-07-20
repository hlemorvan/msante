import { expect, test } from '@playwright/test'

/**
 * Runs against the real stack (see playwright.config.ts) -- no mocked
 * network calls. Timeouts are generous because the analyze/propose nodes
 * make real calls through the gateway's LLM proxy (Anthropic, the local
 * vLLM fallback, or the STUB -- whichever is configured, see README).
 */

test.describe('Nurse triage assistant', () => {
  test('full flow: login, question, interrupt, validation, conclusion', async ({ page }) => {
    await page.goto('/')

    await page.getByTestId('tenant-select').selectOption('tenant-a')
    await page.getByTestId('login-button').click()
    await expect(page.getByTestId('auth-badge')).toBeVisible()

    await page.getByTestId('message-input').fill('Patient p2: chest pain since this morning.')
    await page.getByTestId('send-button').click()

    // The tool_call for get_patient_summary (legacy Java lookup) renders
    // as a chat bubble before the interrupt form appears.
    await expect(page.getByTestId('chat-message').first()).toBeVisible()
    await expect(page.getByTestId('validation-form')).toBeVisible()

    await page.getByTestId('form-field-decision').selectOption('approve')
    await page.getByTestId('form-field-comment').fill('Nothing to report')
    await page.getByTestId('form-submit').click()

    await expect(page.getByTestId('validation-form')).not.toBeVisible()
    await expect(page.getByTestId('concluded')).toBeVisible()
  })

  test('switching tenant and logging in again resets the conversation', async ({ page }) => {
    await page.goto('/')

    await page.getByTestId('tenant-select').selectOption('tenant-a')
    await page.getByTestId('login-button').click()
    await page.getByTestId('message-input').fill('Persistent cough for 3 days.')
    await page.getByTestId('send-button').click()
    await expect(page.getByTestId('chat-message').first()).toBeVisible()

    await page.getByTestId('tenant-select').selectOption('tenant-b')
    await page.getByTestId('login-button').click()

    await expect(page.getByTestId('auth-badge')).toHaveText('Logged in as tenant-b')
    await expect(page.getByTestId('chat-message')).toHaveCount(0)
  })
})
