const { expect } = require('@playwright/test');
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
        .substring(0, 120);
}

class AProcureNonRagSearchRelevancy {
    constructor(page) {
        this.page = page;

        this.qaUrl = 'https://qa.aprocure.ai/';
        this.businessUrl = 'https://business-qa.aprocure.ai/';

        this.loginButton = page.getByRole('link', { name: 'Log In' });
        this.usernameTxtBox = page.locator('#username');
        this.passwordTxtBox = page.locator('#password');
        this.signInButton = page.getByRole('button', { name: 'Sign In' });

        this.onePlatformText = page.getByRole('heading', { name: 'One Platform.' });
        this.federalSledText = page.getByRole('heading', { name: 'Federal & SLED, no limits' });

        this.resultTitles = page.locator('h2[title="Click to view opportunity details"]:visible');
        this.resultDescriptions = page.locator('p.text-gray-700.line-clamp-5.leading-normal:visible');

        this.noResultsHeading = page.locator('h2').filter({ hasText: /No results found for/i }).first();
        this.noResultsImage = page.locator('img[alt="No results found"]').first();
    }

    async launchApplication() {
        await this.page.goto(this.qaUrl, { waitUntil: 'domcontentloaded' });
        await expect(this.loginButton).toBeVisible({ timeout: 30000 });
    }

    async clickLoginButton() {
        await expect(this.loginButton).toBeVisible({ timeout: 30000 });
        await this.loginButton.click();
        await expect(this.page).toHaveURL(/account-qa\.aprocure\.ai\/login/, { timeout: 30000 });
    }

    async login(username, password) {
        await expect(this.usernameTxtBox).toBeVisible({ timeout: 30000 });
        await this.usernameTxtBox.fill(username);

        await expect(this.passwordTxtBox).toBeVisible({ timeout: 30000 });
        await this.passwordTxtBox.fill(password);

        await expect(this.signInButton).toBeVisible({ timeout: 30000 });
        await this.signInButton.click();

        await expect(this.page).toHaveURL(this.businessUrl, { timeout: 60000 });
    }

    async verifyHomePageText() {
        await expect(this.onePlatformText).toBeVisible({ timeout: 30000 });
        await expect(this.federalSledText).toBeVisible({ timeout: 30000 });
    }

    buildSearchUrl(keyword, useLocation, location) {
        const cleanKeyword = normalizeText(keyword);
        const cleanLocation = useLocation && location ? normalizeText(location) : '';

        const encodedPathKeyword = encodeURIComponent(cleanKeyword);
        const params = new URLSearchParams();

        params.set('keywords', cleanKeyword);
        params.set('location', cleanLocation);
        params.set('country', '');
        params.set('page', '1');
        params.set('size', '10');
        params.set('reset_filter', 'true');
        params.set('state', String(Date.now()));
        params.set('mode', 'standard');

        return `${this.businessUrl}q/${encodedPathKeyword}?${params.toString()}`;
    }

    async openSearchResultPage(keyword, useLocation, location) {
        const searchUrl = this.buildSearchUrl(keyword, useLocation, location);

        await this.page.goto(searchUrl, { waitUntil: 'domcontentloaded', timeout: 60000 });
        await this.page.waitForLoadState('networkidle', { timeout: 20000 }).catch(() => {});

        await this.verifySearchURL(keyword, useLocation, location);
    }

    async verifySearchURL(keyword, useLocation, inputLocation) {
        await expect
            .poll(() => this.page.url(), { timeout: 30000 })
            .toContain('/q/');

        const url = new URL(this.page.url());

        const actualKeyword = normalizeText(url.searchParams.get('keywords'));
        const expectedKeyword = normalizeText(keyword);

        expect(actualKeyword.toLowerCase()).toBe(expectedKeyword.toLowerCase());

        const actualLocation = normalizeText(url.searchParams.get('location'));
        const expectedLocation = useLocation && inputLocation ? normalizeText(inputLocation) : '';

        if (useLocation && expectedLocation) {
            const expectedMainLocation = expectedLocation.split(',')[0].trim().toLowerCase();
            expect(actualLocation.toLowerCase()).toContain(expectedMainLocation);
        } else {
            expect(actualLocation).toBe('');
        }
    }

    async waitForResultOrNoResult() {
        const titleWait = this.resultTitles
            .first()
            .waitFor({ state: 'visible', timeout: 60000 })
            .then(() => 'results')
            .catch(() => null);

        const noResultWait = this.noResultsHeading
            .waitFor({ state: 'visible', timeout: 60000 })
            .then(() => 'no-results')
            .catch(() => null);

        const state = await Promise.race([titleWait, noResultWait]);

        await this.page.waitForTimeout(500);

        return state || 'unknown';
    }

    async captureTopResults(maxResults = 10) {
        const state = await this.waitForResultOrNoResult();

        if (state === 'no-results') {
            return {
                noResultFound: true,
                top10Results: [
                    {
                        rank: 1,
                        title: 'No result Found',
                        description: 'No result Found'
                    }
                ],
                resultCount: 0
            };
        }

        const top10Results = await this.page
            .locator('h2[title="Click to view opportunity details"]:visible')
            .evaluateAll((titleElements, limit) => {
                const cleanText = value => String(value || '').replace(/\s+/g, ' ').trim();

                const isVisible = element => {
                    if (!element) return false;

                    const style = window.getComputedStyle(element);
                    const rect = element.getBoundingClientRect();

                    return style.display !== 'none' &&
                        style.visibility !== 'hidden' &&
                        rect.width > 0 &&
                        rect.height > 0;
                };

                const allVisibleTitles = titleElements.filter(isVisible).slice(0, limit);

                const allVisibleDescriptions = Array.from(
                    document.querySelectorAll('p.text-gray-700.line-clamp-5.leading-normal')
                ).filter(isVisible);

                const findDescriptionFromAncestor = titleElement => {
                    let node = titleElement.parentElement;

                    for (let i = 0; i < 6 && node; i++) {
                        const description = node.querySelector('p.text-gray-700.line-clamp-5.leading-normal');

                        if (description && isVisible(description)) {
                            return cleanText(description.textContent);
                        }

                        node = node.parentElement;
                    }

                    return '';
                };

                return allVisibleTitles
                    .map((titleElement, index) => {
                        const titleRect = titleElement.getBoundingClientRect();
                        const nextTitleElement = allVisibleTitles[index + 1];
                        const nextTitleTop = nextTitleElement ? nextTitleElement.getBoundingClientRect().top : Number.POSITIVE_INFINITY;

                        const matchingDescription = allVisibleDescriptions
                            .filter(descriptionElement => {
                                const descriptionRect = descriptionElement.getBoundingClientRect();
                                return descriptionRect.top >= titleRect.top - 5 && descriptionRect.top < nextTitleTop - 5;
                            })
                            .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top)[0];

                        const title = cleanText(titleElement.textContent);
                        const description = matchingDescription
                            ? cleanText(matchingDescription.textContent)
                            : findDescriptionFromAncestor(titleElement);

                        return {
                            rank: index + 1,
                            title,
                            description
                        };
                    })
                    .filter(item => item.title);
            }, maxResults)
            .catch(() => []);

        return {
            noResultFound: false,
            top10Results,
            resultCount: top10Results.length
        };
    }

    async captureNoResultScreenshot(testCase, keyword) {
        const screenshotDir = path.resolve('output', 'aProcureOutputFolder', 'no-result-screenshots');
        fs.mkdirSync(screenshotDir, { recursive: true });

        const safeTestCase = sanitizeFileName(testCase || 'unknown_testcase');
        const safeKeyword = sanitizeFileName(keyword || 'unknown_keyword');

        const screenshotPath = path.join(screenshotDir, `${safeTestCase}_${safeKeyword}.png`);

        await this.page.screenshot({ path: screenshotPath, fullPage: true });

        return screenshotPath;
    }

    async captureErrorScreenshot(testCase, keyword) {
        const screenshotDir = path.resolve('output', 'aProcureOutputFolder', 'error-screenshots');
        fs.mkdirSync(screenshotDir, { recursive: true });

        const safeTestCase = sanitizeFileName(testCase || 'unknown_testcase');
        const safeKeyword = sanitizeFileName(keyword || 'unknown_keyword');

        const screenshotPath = path.join(screenshotDir, `${safeTestCase}_${safeKeyword}_error.png`);

        await this.page.screenshot({ path: screenshotPath, fullPage: true }).catch(() => {});

        return screenshotPath;
    }

    async searchKeywordAndLocation({ testCase, keyword, useLocation, location }) {
        await this.openSearchResultPage(keyword, useLocation, location);

        const captureResult = await this.captureTopResults(10);

        let noResultScreenshot = null;

        if (captureResult.noResultFound) {
            noResultScreenshot = await this.captureNoResultScreenshot(testCase, keyword);
        }

        return {
            keyword,
            useLocation,
            inputLocation: useLocation && location ? location : null,
            selectedLocation: useLocation && location ? location : null,
            currentUrl: this.page.url(),

            top10Results: captureResult.top10Results,
            resultCount: captureResult.resultCount,

            noResultFound: captureResult.noResultFound,
            noResultScreenshot
        };
    }
}

module.exports = { AProcureNonRagSearchRelevancy };