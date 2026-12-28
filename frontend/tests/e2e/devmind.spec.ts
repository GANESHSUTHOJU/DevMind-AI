import { expect, test } from '@playwright/test';

test.describe('DevMind AI E2E Platform Smoke & Core Journey', () => {
  test('landing page -> register -> create template project -> IDE Diff & SandboxTerminal -> Git Control', async ({
    page,
  }) => {
    const uid = Math.random().toString(36).slice(2, 9);
    const email = `e2e_${uid}@example.com`;
    const username = `e2e_${uid}`;
    const projectName = `E2E-Project-${uid}`;

    // 1. Landing page renders in Light theme by default
    await page.goto('/');
    await expect(page.getByText('Your Autonomous AI Software Engineering Team.')).toBeVisible();
    await page.getByRole('link', { name: /Start Building/i }).first().click();

    // 2. Register new user
    await expect(page).toHaveURL(/\/auth/);
    await page.getByRole('button', { name: /^register$/i }).click();
    await page.getByPlaceholder('you@domain.com').fill(email);
    await page.getByPlaceholder('principal_dev').fill(username);
    await page.getByPlaceholder('Alex Rivera').fill('E2E Engineer');
    await page.getByPlaceholder('••••••••••••').fill('StrongPass!123');
    await page.getByRole('button', { name: 'Create Account' }).click();

    // 3. Dashboard loads real stats and lets us create a project
    await expect(page).toHaveURL(/\/dashboard/);
    await expect(page.getByText('Engineering Command Center')).toBeVisible();

    await page.getByPlaceholder('Project Title (e.g., Billing API)').fill(projectName);
    await page.getByLabel('Template selector').selectOption('react-web');
    await page.getByRole('button', { name: /Create & Open Workspace/i }).click();

    // 4. IDE Workspace renders with explorer, Monaco Code/Diff tabs, Live Preview iframe, xterm SandboxTerminal
    await expect(page).toHaveURL(/\/workspace/);
    await expect(page.getByText(/Explorer \(/i)).toBeVisible();
    await expect(page.getByText('App.tsx')).toBeVisible();

    // Switch between Code Editor, Diff, and Live Preview & assert preview iframe renders React DOM
    await page.getByRole('button', { name: /^Diff$/i }).click();
    await page.getByRole('button', { name: /Live Preview/i }).click();
    const previewFrame = page.locator('iframe[title="Application Preview"]');
    await expect(previewFrame).toBeVisible();
    await expect(page.frameLocator('iframe[title="Application Preview"]').getByText('DevMind Web Starter')).toBeVisible({
      timeout: 15000,
    });
    await page.getByRole('button', { name: /Code Editor/i }).click();

    // Create a new folder and new file in the workspace explorer
    await page.getByPlaceholder('src/app.py').fill('components');
    await page.getByRole('button', { name: 'Create folder' }).click();
    await expect(page.getByRole('button', { name: 'components', exact: true })).toBeVisible();
    await page.getByPlaceholder('src/app.py').fill('notes_e2e.py');
    await page.getByRole('button', { name: 'Create file' }).click();
    await expect(page.getByText('notes_e2e.py')).toBeVisible();

    // Execute terminal command inside isolated sandbox panel
    await page.getByPlaceholder('pytest -q').fill('ls');
    await page.getByRole('button', { name: 'Execute' }).click();

    // 5. Navigate to Deployments Center: generate Dockerfile/CI, deploy local, approve production deploy, and rollback
    await page.getByRole('link', { name: /Deployments/i }).click();
    await expect(page).toHaveURL(/\/deployments/);
    await expect(page.getByText('Deployment Readiness Checks', { exact: true })).toBeVisible();
    await page.getByRole('button', { name: /Generate Dockerfile & CI/i }).click();
    await expect(page.getByText('Dockerfile present')).toBeVisible();

    await page.getByRole('button', { name: /Prepare Deployment/i }).click();
    await expect(page.getByText(/local · prepared/i)).toBeVisible();

    await page.getByLabel('Deployment environment').selectOption('production');
    await page.getByRole('button', { name: /Request Production Approval/i }).click();
    await expect(page.getByText('Pending Production Deployment Approvals')).toBeVisible();
    await page.getByRole('button', { name: /Approve & Deploy/i }).click();
    await expect(page.getByText(/production · prepared/i)).toBeVisible();

    await page.getByRole('button', { name: /Rollback/i }).first().click();
    await expect(page.getByText(/rolled_back/i).first()).toBeVisible();

    // 6. Navigate to Git Control: set target repo, commit locally, request approved remote push & PR
    await page.getByRole('link', { name: /Git Control/i }).click();
    await expect(page).toHaveURL(/\/git/);
    await expect(page.getByRole('heading', { name: /Branch:/i })).toBeVisible();
    await page.getByPlaceholder('owner/repo or https://github.com/owner/repo').fill('acme/demo-app');
    await page.getByRole('button', { name: /Set Target Repo/i }).click();
    await expect(page.getByText('acme/demo-app', { exact: true }).first()).toBeVisible();

    await page.getByPlaceholder('feat: implement validated service').fill('feat: ready to ship');
    await page.getByRole('button', { name: /^Commit$/i }).click();
    await expect(page.getByText('feat: ready to ship')).toBeVisible();

    await page.getByRole('button', { name: /Request Approved Remote Push/i }).click();
    await expect(page.getByText('Pending Remote Repository Approvals')).toBeVisible();
    await expect(page.getByRole('button', { name: /Import Repo/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Prepare Approval-Gated PR/i })).toBeVisible();
  });

  test('complete platform verification across Planning, Agents, Repo Intel, Testing, Security, Docs, Memory, Observability, Settings, Command Palette, and Theme', async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(String(err)));

    const uid = Math.random().toString(36).slice(2, 9);
    const email = `e2e_full_${uid}@example.com`;
    const username = `e2efull_${uid}`;
    const projectName = `Full-Py-API-${uid}`;

    // 1. Register user via AuthPage and verify Back to Landing link works cleanly first
    await page.goto('/auth');
    await expect(page.getByRole('link', { name: /Back to Landing Page/i })).toBeVisible();
    await page.getByRole('button', { name: /^register$/i }).click();
    await page.getByPlaceholder('you@domain.com').fill(email);
    await page.getByPlaceholder('principal_dev').fill(username);
    await page.getByPlaceholder('Alex Rivera').fill('Full QA Engineer');
    await page.getByPlaceholder('••••••••••••').fill('StrongPass!123');
    await page.getByRole('button', { name: 'Create Account' }).click();

    // 2. Dashboard -> Create python-api starter project
    await expect(page).toHaveURL(/\/dashboard/);
    await page.getByPlaceholder('Project Title (e.g., Billing API)').fill(projectName);
    await page.getByLabel('Template selector').selectOption('python-api');
    await page.getByRole('button', { name: /Create & Open Workspace/i }).click();
    await expect(page).toHaveURL(/\/workspace/);

    // 3. Planning Center
    await page.getByRole('link', { name: /^Planning$/i }).click();
    await expect(page).toHaveURL(/\/planning/);
    await expect(page.getByRole('heading', { name: /Intelligent Project Planning/i })).toBeVisible();

    // 4. Agent Command Center (18 specialized agents + ReactFlow DAG)
    await page.getByRole('link', { name: /Agent Center/i }).click();
    await expect(page).toHaveURL(/\/agents/);
    await expect(page.getByRole('heading', { name: /Agent Command Center/i })).toBeVisible();
    await expect(page.getByText(/Management:/i)).toBeVisible();
    await expect(page.getByTestId('rf__node-supervisor')).toBeVisible();
    await expect(page.getByText('Supervisor Agent', { exact: true })).toBeVisible();
    await expect(page.getByText('Knowledge & Memory Agent', { exact: true }).first()).toBeVisible();

    // 5. Repository Intelligence: Incremental Re-Index + Hybrid RAG search
    await page.getByRole('link', { name: /Repo Intel/i }).click();
    await expect(page).toHaveURL(/\/intelligence/);
    await expect(page.getByRole('heading', { name: /Repository Intelligence/i })).toBeVisible();
    await page.getByRole('button', { name: /Incremental Re-Index/i }).click();
    await page.getByPlaceholder('Semantic / symbol / dependency search...').fill('FastAPI health');
    await page.getByRole('button', { name: /Retrieve Evidence/i }).click();

    // 6. Testing & Self-Healing Center
    await page.getByRole('link', { name: /Test & Heal/i }).click();
    await expect(page).toHaveURL(/\/testing/);
    await expect(page.getByRole('heading', { name: /Testing & Self-Healing Center/i })).toBeVisible();
    await page.getByRole('button', { name: /^Run Tests$/i }).click();
    await expect(page.getByText(/Status:\s*(passed|failed|sandbox_unavailable)/i).first()).toBeVisible({
      timeout: 20000,
    });

    // 7. Security & Code Review Center
    await page.getByRole('link', { name: /^Security$/i }).click();
    await expect(page).toHaveURL(/\/security/);
    await expect(page.getByRole('heading', { name: /Security & Code Review Center/i })).toBeVisible();
    await page.getByRole('button', { name: /Run Security & Quality Scan/i }).click();

    // 8. Documentation Studio
    await page.getByRole('link', { name: /Docs Studio/i }).click();
    await expect(page).toHaveURL(/\/docs/);
    await expect(page.getByRole('heading', { name: /Documentation Studio/i }).first()).toBeVisible();
    await page.getByRole('button', { name: /Generate readme/i }).click();
    await expect(page.getByText('Generated README.md')).toBeVisible({ timeout: 15000 });
    await expect(page.locator('textarea')).toHaveValue(new RegExp(projectName));

    // 9. Memory & RAG Center
    await page.getByRole('link', { name: /Memory & RAG/i }).click();
    await expect(page).toHaveURL(/\/memory/);
    await expect(page.getByRole('heading', { name: /Memory & Knowledge Center/i })).toBeVisible();
    await page.getByPlaceholder('Memory Title / Convention').fill('E2E Auth Standard');
    await page
      .getByPlaceholder(/Store architectural decision/i)
      .fill('Use Argon2id password hashing and rotating sessions.');
    await page.getByRole('button', { name: /Add Memory Entry/i }).click();
    await expect(page.getByText('E2E Auth Standard')).toBeVisible();

    // 10. AI Observability Center
    await page.getByRole('link', { name: /Observability/i }).click();
    await expect(page).toHaveURL(/\/observability/);
    await expect(page.getByRole('heading', { name: /AI Observability Center/i })).toBeVisible();
    await expect(page.getByText('LLM Requests')).toBeVisible();

    // 11. Settings & AI Provider Gateway
    await page.getByRole('link', { name: /^Settings$/i }).click();
    await expect(page).toHaveURL(/\/settings/);
    await expect(page.getByRole('heading', { name: /Settings & AI Provider Gateway/i })).toBeVisible();
    await expect(page.getByRole('button', { name: /Test Ollama/i })).toBeVisible();
    await page.getByRole('button', { name: /Save Configuration/i }).click();

    // 12. Command Palette shortcut & Light/Dark Theme toggle
    await page.getByRole('button', { name: /Command Palette/i }).click();
    await expect(page.getByPlaceholder('Jump to page or engineering center...')).toBeVisible();
    await page.keyboard.press('Escape');

    const rootEl = page.locator('html');
    const hadLightBefore = await rootEl.evaluate((el) => el.classList.contains('light'));
    await page.getByRole('button', { name: /Toggle light or dark theme/i }).first().click();
    const hasLightAfter = await rootEl.evaluate((el) => el.classList.contains('light'));
    expect(hasLightAfter).toBe(!hadLightBefore);

    // 13. Sign Out -> Auth Page -> Back to Landing Page
    await page.getByRole('button', { name: /Sign Out/i }).click();
    await expect(page).toHaveURL(/\/auth/);
    await page.getByRole('link', { name: /Back to Landing Page/i }).click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByText('Your Autonomous AI Software Engineering Team.')).toBeVisible();

    expect(pageErrors).toEqual([]);
  });

  test('in-workspace all-in-one flow: generate/edit code -> run live preview -> Git commit & push request -> build Dockerfile & deploy inside Workspace only', async ({
    page,
  }) => {
    const pageErrors: string[] = [];
    page.on('pageerror', (err) => pageErrors.push(String(err)));

    const uid = Math.random().toString(36).slice(2, 9);
    const email = `e2e_ship_${uid}@example.com`;
    const username = `e2eship_${uid}`;
    const projectName = `Ship-In-Workspace-${uid}`;

    // 1. Register & create react-web project -> lands directly in /workspace
    await page.goto('/auth');
    await page.getByRole('button', { name: /^register$/i }).click();
    await page.getByPlaceholder('you@domain.com').fill(email);
    await page.getByPlaceholder('principal_dev').fill(username);
    await page.getByPlaceholder('Alex Rivera').fill('Workspace Shipper');
    await page.getByPlaceholder('••••••••••••').fill('StrongPass!123');
    await page.getByRole('button', { name: 'Create Account' }).click();

    await expect(page).toHaveURL(/\/dashboard/);
    await page.getByPlaceholder('Project Title (e.g., Billing API)').fill(projectName);
    await page.getByLabel('Template selector').selectOption('react-web');
    await page.getByRole('button', { name: /Create & Open Workspace/i }).click();
    await expect(page).toHaveURL(/\/workspace/);

    // 2. Dispatch real AI Assistant request & create a workspace module inside /workspace
    await page
      .getByPlaceholder(/Ask about @files or say/i)
      .fill('Build a modern Login & Signup UI');
    await page.getByRole('button', { name: /Send to Assistant/i }).click();
    await expect(page.getByText(/You · chat/i)).toBeVisible({ timeout: 20000 });

    await page.getByPlaceholder('src/app.py').fill('src/feature.ts');
    await page.getByRole('button', { name: 'Create file' }).click();
    await expect(page.getByText('feature.ts')).toBeVisible();

    // 3. Click Run right inside /workspace & verify Live Preview DOM renders
    await page.getByRole('button', { name: /^Run$/i }).click();
    await expect(page.frameLocator('iframe[title="Application Preview"]').getByText('DevMind Web Starter')).toBeVisible({
      timeout: 15000,
    });

    // 3b. Click Live Server -> opens full-page browser tab at /preview/:projectId cleanly
    const [liveTab] = await Promise.all([
      page.context().waitForEvent('page'),
      page.getByRole('link', { name: /^Live Server$/i }).click(),
    ]);
    await expect(liveTab).toHaveURL(/\/preview\//);
    await expect(liveTab.getByText(/DevMind Live Server/i)).toBeVisible();
    await expect(
      liveTab.frameLocator('iframe[title="Full-Page Live Server Preview"]').getByText('DevMind Web Starter'),
    ).toBeVisible({ timeout: 15000 });
    await liveTab.close();

    // 4. Open Workspace Ship Center (Git & Deploy) WITHOUT leaving /workspace
    await page.getByRole('button', { name: /Git & Deploy/i }).click();
    const dialog = page.getByRole('dialog', { name: /In-Workspace Git and Deploy/i });
    await expect(dialog).toBeVisible();

    // 4a. Git & GitHub tab inside Workspace
    await dialog.getByPlaceholder('owner/repo').fill('acme/workspace-ship');
    await dialog.getByRole('button', { name: /^Set Repo$/i }).click();
    await expect(dialog.getByText('acme/workspace-ship').first()).toBeVisible();

    await dialog.getByPlaceholder('Commit message...').fill('feat: ship from IDE workspace');
    await dialog.getByRole('button', { name: /Commit Changes/i }).click();
    await expect(dialog.getByText('feat: ship from IDE workspace')).toBeVisible();

    await dialog.getByRole('button', { name: /Request Remote Push/i }).click();
    await expect(dialog.getByText('Pending Remote Push Approvals')).toBeVisible();

    // 4b. Build & Deploy tab inside the exact same Workspace modal
    await dialog.getByRole('button', { name: /2\. Build & Deploy/i }).click();
    await dialog.getByRole('button', { name: /Generate Dockerfile & CI/i }).click();
    await expect(dialog.getByText('Dockerfile present')).toBeVisible();

    await dialog.getByRole('button', { name: /^Deploy Now$/i }).click();
    await expect(dialog.getByText(/local · prepared/i)).toBeVisible();

    await dialog.getByLabel('Workspace deploy environment').selectOption('production');
    await dialog.getByRole('button', { name: /Request Prod Approval/i }).click();
    await expect(dialog.getByText('Pending Production Approvals')).toBeVisible();
    await dialog.getByRole('button', { name: /Approve & Deploy/i }).click();
    await expect(dialog.getByText(/production · prepared/i)).toBeVisible();

    await dialog.getByRole('button', { name: /Rollback/i }).first().click();
    await expect(dialog.getByText(/rolled_back/i).first()).toBeVisible();

    await dialog.getByRole('button', { name: /Close Git and Deploy modal/i }).click();
    await expect(dialog).not.toBeVisible();
    await expect(page).toHaveURL(/\/workspace/);

    expect(pageErrors).toEqual([]);
  });
});
