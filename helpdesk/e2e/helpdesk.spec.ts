import { expect, test } from '@playwright/test'

test('an operator sees which orders need attention', async ({ page }) => {
  await page.goto('/')
  const order = page.getByRole('article').filter({ hasText: 'SAMPLE-WO-102' })
  await expect(order).toContainText('3 to check')
  await expect(order).toContainText('PRESS-02 is not running')
})

test('a supervisor corrects and approves a handover', async ({ page }) => {
  await page.goto('/#handover')
  await page.getByRole('button', { name: 'Draft handover' }).click()
  const draft = page.getByRole('article').first()
  await expect(draft).toContainText('Written by fixed rules, not AI')
  await draft.getByRole('button', { name: 'Approve' }).click()
  await expect(draft.getByRole('alert')).toHaveText('Type your name first')
  await draft.getByLabel('Check and correct the text').fill('Corrected handover')
  await draft.getByLabel('Your name').fill('Jazz')
  await draft.getByRole('button', { name: 'Approve' }).click()
  await expect(draft).toContainText('Approved by Jazz')
  await expect(draft).toContainText('Corrected handover')
})

test('a repeated question becomes self-service', async ({ page }) => {
  const ask = async () => {
    await page.goto('/#ask')
    await page.getByLabel('Your question').fill('How do I record scrap?')
    await page.getByRole('button', { name: 'Ask' }).click()
    return page.getByRole('article').first()
  }
  await expect(await ask()).toContainText('Needs a person')
  await page.goto('/#support')
  const group = page.getByRole('article').filter({ hasText: 'How do I record scrap?' })
  await group.getByText('Write a guide').click()
  await group.getByLabel('Answer for operators').fill('Press Scrap on the machine screen and choose a reason.')
  await group.getByLabel('Your name').fill('Jazz')
  await group.getByRole('button', { name: 'Publish guide' }).click()
  await expect(group).toContainText('Guide by Jazz')
  await expect(await ask()).toContainText('From a published guide')
})
