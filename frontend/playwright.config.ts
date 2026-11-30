import { defineConfig } from '@playwright/test';
export default defineConfig({ testDir: './tests', use: { baseURL: 'http://127.0.0.1:5173', ...(process.env.PLAYWRIGHT_CHROME_PATH ? { launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROME_PATH } } : {}) }, webServer: [{ command: 'npm run dev -- --port 5173', url: 'http://127.0.0.1:5173', reuseExistingServer: true }] });
