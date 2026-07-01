const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');

function normalizeText(value) {
    return String(value || '').replace(/\s+/g, ' ').trim();
}

function sanitizeFileName(value) {
    return String(value || '')
        .replace(/[<>:"/\\|?*\x00-\x1F]/g, '')
        .replace(/\s+/g, '_')
        .trim()
        .substring(0, 100);
}

function readKeywords(keywordJsonPath) {
    if (!fs.existsSync(keywordJsonPath)) {
        throw new Error(`Keyword JSON file not found: ${keywordJsonPath}`);
    }

    const rawData = JSON.parse(fs.readFileSync(keywordJsonPath, 'utf-8'));

    if (!Array.isArray(rawData)) {
        throw new Error(`Keyword JSON should be an array. Found: ${typeof rawData}`);
    }

    return rawData.map(keyword => normalizeText(keyword)).filter(Boolean);
}

function buildSearchUrl(keyword) {
    const businessUrl = 'https://business-qa.aprocure.ai/';
    const cleanKeyword = normalizeText(keyword);
    const encodedPathKeyword = encodeURIComponent(cleanKeyword);

    const params = new URLSearchParams();
    params.set('keywords', cleanKeyword);
    params.set('location', '');
    params.set('country', '');
    params.set('page', '1');
    params.set('size', '10');
    params.set('reset_filter', 'true');
    params.set('state', String(Date.now()));
    params.set('mode', 'standard');

    return `${businessUrl}q/${encodedPathKeyword}?${params.toString()}`;
}

function writeJsonFile(filePath, data) {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, JSON.stringify(data, null, 2));
}

async function loginToAProcure(page, username, password) {
    await page.goto('https://qa.aprocure.ai/', { waitUntil: 'domcontentloaded', timeout: 60000 });

    const loginButton = page.getByRole('link', { name: 'Log In' });
    await expect(loginButton).toBeVisible({ timeout: 30000 });
    await loginButton.click();

    await expect(page).toHaveURL(/account-qa\.aprocure\.ai\/login/, { timeout: 30000 });

    await expect(page.locator('#username')).toBeVisible({ timeout: 30000 });
    await page.locator('#username').fill(username);

    await expect(page.locator('#password')).toBeVisible({ timeout: 30000 });
    await page.locator('#password').fill(password);

    await page.getByRole('button', { name: 'Sign In' }).click();

    await expect(page).toHaveURL('https://business-qa.aprocure.ai/', { timeout: 60000 });

    await expect(page.getByRole('heading', { name: 'One Platform.' })).toBeVisible({ timeout: 30000 });
    await expect(page.getByRole('heading', { name: 'Federal & SLED, no limits' })).toBeVisible({ timeout: 30000 });
}

async function openKeywordSearch(page, keyword) {
    const searchUrl = buildSearchUrl(keyword);

    await page.goto(searchUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });
    await page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => { });

    await expect.poll(() => page.url(), { timeout: 30000 }).toContain('/q/');

    const url = new URL(page.url());
    const actualKeyword = normalizeText(url.searchParams.get('keywords'));

    expect(actualKeyword.toLowerCase()).toBe(normalizeText(keyword).toLowerCase());
}

async function getSearchResultState(page) {
    const resultTitle = page.locator('h2[title="Click to view opportunity details"]:visible').first();

    const noResultHeading = page
        .locator('h2')
        .filter({ hasText: /No results found/i })
        .first();

    const noResultImage = page.locator('img[alt="No results found"]').first();

    const resultWait = resultTitle
        .waitFor({ state: 'visible', timeout: 60000 })
        .then(() => 'results')
        .catch(() => null);

    const noResultHeadingWait = noResultHeading
        .waitFor({ state: 'visible', timeout: 60000 })
        .then(() => 'no-results')
        .catch(() => null);

    const noResultImageWait = noResultImage
        .waitFor({ state: 'visible', timeout: 60000 })
        .then(() => 'no-results')
        .catch(() => null);

    const state = await Promise.race([
        resultWait,
        noResultHeadingWait,
        noResultImageWait
    ]);

    await page.waitForTimeout(1000);

    return state || 'unknown';
}

async function captureNoResultScreenshot(page, keyword, index) {
    const screenshotDir = path.resolve('output', 'aProcureOutputFolder', 'no-result-found-screenshots');
    fs.mkdirSync(screenshotDir, { recursive: true });

    const serialNo = String(index).padStart(3, '0');
    const screenshotPath = path.join(screenshotDir, `${serialNo}_${sanitizeFileName(keyword)}.png`);

    await page.screenshot({ path: screenshotPath, fullPage: true });

    return screenshotPath;
}

async function captureErrorScreenshot(page, keyword, index) {
    const screenshotDir = path.resolve('output', 'aProcureOutputFolder', 'error-screenshots');
    fs.mkdirSync(screenshotDir, { recursive: true });

    const serialNo = String(index).padStart(3, '0');
    const screenshotPath = path.join(screenshotDir, `${serialNo}_${sanitizeFileName(keyword)}_error.png`);

    await page.screenshot({ path: screenshotPath, fullPage: true }).catch(() => { });

    return screenshotPath;
}

test.describe('aProcure No Result Found Screenshot Capture', () => {
    test('Capture screenshots for keywords which return No Results Found', async ({ page }) => {
        test.setTimeout(90 * 60 * 1000);

        const keywordJsonPath = process.env.KEYWORD_JSON || path.resolve('results', 'Keyword.json');
        const screenshotSummaryPath = path.resolve('output', 'aProcureOutputFolder', 'no_result_found_screenshot_summary.json');

        const username = process.env.APROCURE_USERNAME || process.env.EMAIL || 'sukreet@instantmarkets.com';
        const password = process.env.APROCURE_PASSWORD || process.env.PASSWORD || 'Welcome@12';

        const keywords = readKeywords(keywordJsonPath);

        expect(keywords.length, 'No keywords found in Keyword.json').toBeGreaterThan(0);

        const summary = {
            inputFile: keywordJsonPath,
            totalKeywords: keywords.length,
            scannedKeywords: 0,
            noResultScreenshotCount: 0,
            errorCount: 0,
            noResultScreenshots: [],
            errors: [],
            startedAt: new Date().toISOString(),
            completedAt: null
        };

        writeJsonFile(screenshotSummaryPath, summary);

        await loginToAProcure(page, username, password);

        for (let i = 0; i < keywords.length; i++) {
            const keyword = keywords[i];
            const currentIndex = i + 1;

            console.log(`Checking ${currentIndex}/${keywords.length}: ${keyword}`);

            try {
                await openKeywordSearch(page, keyword);

                const state = await getSearchResultState(page);

                summary.scannedKeywords += 1;

                if (state === 'no-results') {
                    const screenshotPath = await captureNoResultScreenshot(page, keyword, currentIndex);

                    console.log(`No result screenshot saved: ${screenshotPath}`);

                    summary.noResultScreenshots.push({
                        keyword,
                        url: page.url(),
                        screenshotPath,
                        capturedAt: new Date().toISOString()
                    });

                    summary.noResultScreenshotCount = summary.noResultScreenshots.length;
                } else if (state === 'results') {
                    console.log(`Results found: ${keyword}`);
                } else {
                    const errorScreenshot = await captureErrorScreenshot(page, keyword, currentIndex);

                    console.log(`Unknown state screenshot saved: ${errorScreenshot}`);

                    summary.errors.push({
                        keyword,
                        url: page.url(),
                        error: 'Neither result titles nor no-results message appeared within timeout',
                        errorScreenshot,
                        capturedAt: new Date().toISOString()
                    });

                    summary.errorCount = summary.errors.length;
                }
            } catch (error) {
                const errorScreenshot = await captureErrorScreenshot(page, keyword, currentIndex);

                console.log(`FAILED keyword: ${keyword} | ${error.message}`);

                summary.scannedKeywords += 1;

                summary.errors.push({
                    keyword,
                    url: page.url(),
                    error: error.message,
                    errorScreenshot,
                    capturedAt: new Date().toISOString()
                });

                summary.errorCount = summary.errors.length;
            }

            writeJsonFile(screenshotSummaryPath, summary);
        }

        summary.completedAt = new Date().toISOString();
        writeJsonFile(screenshotSummaryPath, summary);

        console.log(`Screenshot summary written to: ${screenshotSummaryPath}`);
        console.log(`Total keywords: ${summary.totalKeywords}`);
        console.log(`Scanned keywords: ${summary.scannedKeywords}`);
        console.log(`No result screenshots: ${summary.noResultScreenshotCount}`);
        console.log(`Errors: ${summary.errorCount}`);
    });
});