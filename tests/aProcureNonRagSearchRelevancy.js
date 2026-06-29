const { expect } = require('@playwright/test');
const path = require('path');
const fs = require('fs');

function normalizeText(value) {
    return String(value || '').replace(/\s+/g, ' ').trim();
}

function escapeRegExp(value) {
    return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

class AProcureNonRagSearchRelevancy {
    constructor(page) {
        this.page = page;

        this.loginButton = page.getByRole('link', { name: 'Log In' });
        this.usernameTxtBox = page.locator('#username');
        this.passwordTxtBox = page.locator('#password');
        this.signInButton = page.getByRole('button', { name: 'Sign In' });

        this.onePlatformText = page.getByRole('heading', { name: 'One Platform.' });
        this.federalSledText = page.getByRole('heading', { name: 'Federal & SLED, no limits' });

        this.keywordTxtBox = page.locator('input[role="combobox"]:not(#place):visible').first();
        this.locationTxtBox = page.locator('input#place:visible').first();

        this.locationDropdown = page.locator('ul[role="listbox"]:visible').first();
        this.locationOption = page.locator('li[role="option"]:visible');

        this.searchButton = page.locator('button:has(svg.icon-sparkle):visible').first();

        this.selectedLocationBadge = page.locator('span.bg-primary:visible').filter({ hasText: /^\s*\d+\s*$/ }).first();
        this.removeLocationButton = page.locator('button:has(i.fa-times):visible');

        this.resultTitles = page.locator('h2[title="Click to view opportunity details"]:visible');
        this.noRecordsFound = page.getByText(/No records found/i);
        this.resultTitles = page.locator('h2[title="Click to view opportunity details"]:visible');
        this.noResultsHeading = page.locator('h2.text-xl.font-bold.text-base-content').filter({ hasText: /No results found for/i }).first();
        this.noResultsImage = page.locator('img[alt="No results found"]').first();

    }

    async launchApplication() {
        await this.page.goto('https://qa.aprocure.ai/', { waitUntil: 'domcontentloaded' });
    }

    async clickLoginButton() {
        await expect(this.loginButton).toBeVisible();
        await this.loginButton.click();
        //await expect(this.page).toHaveURL('http://account-qa.aprocure.ai/login');
    }

    async login(username, password) {
        await expect(this.usernameTxtBox).toBeVisible();
        await this.usernameTxtBox.fill(username);

        await expect(this.passwordTxtBox).toBeVisible();
        await this.passwordTxtBox.fill(password);

        await expect(this.signInButton).toBeVisible();
        await this.signInButton.click();

        //await expect(this.page).toHaveURL('https://business-qa.aprocure.ai/', { timeout: 60000 });
    }

    async verifyHomePageText() {
        await expect(this.onePlatformText).toBeVisible();
        await expect(this.federalSledText).toBeVisible();
    }

    async clearKeyword() {
        const keywordInput = this.page.locator('input[role="combobox"]:not(#place):visible').first();

        await expect(keywordInput).toBeVisible({ timeout: 30000 });
        await keywordInput.click();
        await keywordInput.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
        await keywordInput.press('Backspace');
    }

    async clearSelectedLocationIfPresent() {
        const locationBadge = this.page.locator('span.bg-primary:visible').filter({ hasText: /^\s*\d+\s*$/ }).first();
        const isLocationBadgeVisible = await locationBadge.isVisible({ timeout: 1500 }).catch(() => false);

        if (isLocationBadgeVisible) {
            await locationBadge.click({ force: true });

            const removeBtn = this.page.locator('button:has(i.fa-times):visible').first();
            const isRemoveBtnVisible = await removeBtn.isVisible({ timeout: 3000 }).catch(() => false);

            if (isRemoveBtnVisible) {
                await removeBtn.click({ force: true });
                await this.page.waitForTimeout(500);
            }
        }

        const locationInput = this.page.locator('input#place:visible').first();
        const isLocationInputVisible = await locationInput.isVisible({ timeout: 1500 }).catch(() => false);

        if (isLocationInputVisible) {
            await locationInput.click();
            await locationInput.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
            await locationInput.press('Backspace');
        }
    }

    async selectLocationFromDropdown(location) {
        if (!location) return '';

        const locationInput = this.page.locator('input#place:visible').first();

        await expect(locationInput).toBeVisible({ timeout: 30000 });

        await locationInput.click();
        await locationInput.press(process.platform === 'darwin' ? 'Meta+A' : 'Control+A');
        await locationInput.press('Backspace');

        // Important: type like real user instead of direct fill
        await locationInput.pressSequentially(location, { delay: 80 });

        // Important: add space to trigger autocomplete again for repeated locations
        await locationInput.pressSequentially(' ', { delay: 80 });

        const dropdown = this.page.locator('ul[role="listbox"]:visible').first();

        const isDropdownVisible = await dropdown.isVisible({ timeout: 10000 }).catch(() => false);

        if (!isDropdownVisible) {
            await locationInput.click();
            await locationInput.pressSequentially(' ', { delay: 80 });
            await expect(dropdown).toBeVisible({ timeout: 15000 });
        }

        const visibleOptions = this.page.locator('li[role="option"]:visible');

        await expect(visibleOptions.first()).toBeVisible({ timeout: 15000 });

        const exactOption = visibleOptions.filter({
            hasText: new RegExp(`^\\s*${escapeRegExp(location)}\\s*$`, 'i')
        }).first();

        const containsOption = visibleOptions.filter({
            hasText: new RegExp(escapeRegExp(location), 'i')
        }).first();

        const locationMainPart = location.split(',')[0].trim();

        const partialOption = visibleOptions.filter({
            hasText: new RegExp(escapeRegExp(locationMainPart), 'i')
        }).first();

        let optionToSelect;

        if (await exactOption.isVisible({ timeout: 1000 }).catch(() => false)) {
            optionToSelect = exactOption;
        } else if (await containsOption.isVisible({ timeout: 1000 }).catch(() => false)) {
            optionToSelect = containsOption;
        } else if (await partialOption.isVisible({ timeout: 1000 }).catch(() => false)) {
            optionToSelect = partialOption;
        } else {
            optionToSelect = visibleOptions.first();
        }

        const selectedLocation = normalizeText(await optionToSelect.innerText());

        console.log(`Input location: ${location} | Selected location: ${selectedLocation}`);

        await optionToSelect.click({ force: true });

        return selectedLocation;
    }

    async clickSearchButton() {
        const oldUrl = this.page.url();

        const searchBtn = this.page.locator('button:has(svg.icon-sparkle):visible').first();

        await expect(searchBtn).toBeVisible({ timeout: 15000 });
        await expect(searchBtn).toBeEnabled();

        await Promise.all([
            this.page.waitForURL(url => url.href !== oldUrl && url.href.includes('/q/'), { timeout: 60000 }).catch(() => { }),
            searchBtn.click()
        ]);

        await this.page.waitForLoadState('domcontentloaded').catch(() => { });
        await this.page.waitForLoadState('networkidle', { timeout: 15000 }).catch(() => { });
    }

    async verifySearchURL(keyword, useLocation, inputLocation) {
        await this.page.waitForURL(url => url.href.includes('/q/') && url.searchParams.has('keywords'), { timeout: 60000 });

        const url = new URL(this.page.url());

        const actualKeyword = url.searchParams.get('keywords') || '';
        const actualLocation = url.searchParams.get('location') || '';

        expect(actualKeyword.toLowerCase()).toBe(keyword.toLowerCase());

        if (useLocation && inputLocation) {
            const inputMainPart = inputLocation.split(',')[0].trim().toLowerCase();
            expect(actualLocation.toLowerCase()).toContain(inputMainPart);
        } else {
            expect(actualLocation).toBe('');
        }
    }

    async waitForSearchResults() {
        const titlesLocator = this.page.locator('h2[title="Click to view opportunity details"]:visible').first();
        const noResultsLocator = this.page.locator('h2.text-xl.font-bold.text-base-content').filter({ hasText: /No results found for/i }).first();

        const titleWait = titlesLocator.waitFor({ state: 'visible', timeout: 60000 }).then(() => 'titles').catch(() => null);
        const noResultWait = noResultsLocator.waitFor({ state: 'visible', timeout: 60000 }).then(() => 'no-results').catch(() => null);

        const outcome = await Promise.race([titleWait, noResultWait]);

        await this.page.waitForTimeout(800);

        return outcome;
    }
    async captureTop10Titles() {
        const searchState = await this.waitForSearchResults();

        if (searchState === 'no-results') {
            return [];
        }

        const titles = await this.page.locator('h2[title="Click to view opportunity details"]:visible')
            .evaluateAll(elements =>
                elements
                    .slice(0, 10)
                    .map(el => (el.textContent || '').replace(/\s+/g, ' ').trim())
                    .filter(Boolean)
            )
            .catch(() => []);

        return titles;
    }

    async searchKeywordAndLocation({ testCase, keyword, useLocation, location }) {
        const inputLocation = useLocation ? location : null;

        await this.clearKeyword();
        await this.clearSelectedLocationIfPresent();

        const keywordInput = this.page.locator('input[role="combobox"]:not(#place):visible').first();
        await expect(keywordInput).toBeVisible({ timeout: 30000 });
        await keywordInput.fill(keyword);

        let selectedLocation = '';

        if (useLocation && location) {
            selectedLocation = await this.selectLocationFromDropdown(location);
        }

        await this.clickSearchButton();
        await this.verifySearchURL(keyword, useLocation, inputLocation);

        const searchState = await this.waitForSearchResults();

        if (searchState === 'no-results') {
            const screenshotPath = await this.captureNoResultScreenshot(testCase, keyword);

            return {
                keyword,
                useLocation,
                inputLocation,
                selectedLocation,
                currentUrl: this.page.url(),
                top10Titles: ['No result Found'],
                titleCount: 0,
                noResultFound: true,
                noResultScreenshot: screenshotPath
            };
        }

        const top10Titles = await this.page.locator('h2[title="Click to view opportunity details"]:visible')
            .evaluateAll(elements =>
                elements
                    .slice(0, 10)
                    .map(el => (el.textContent || '').replace(/\s+/g, ' ').trim())
                    .filter(Boolean)
            )
            .catch(() => []);

        return {
            keyword,
            useLocation,
            inputLocation,
            selectedLocation,
            currentUrl: this.page.url(),
            top10Titles,
            titleCount: top10Titles.length,
            noResultFound: false,
            noResultScreenshot: null
        };
    }
    sanitizeFileName(value) {
        return String(value || '')
            .replace(/[<>:"/\\|?*\x00-\x1F]/g, '')
            .replace(/\s+/g, '_')
            .trim()
            .substring(0, 120);
    }
    async captureNoResultScreenshot(testCase, keyword) {
        const screenshotDir = path.resolve('output', 'aProcureOutputFolder', 'no-result-screenshots');
        fs.mkdirSync(screenshotDir, { recursive: true });

        const safeTestCase = this.sanitizeFileName(testCase || 'unknown_testcase');
        const safeKeyword = this.sanitizeFileName(keyword || 'unknown_keyword');

        const screenshotPath = path.join(screenshotDir, `${safeTestCase}_${safeKeyword}.png`);

        await this.page.screenshot({ path: screenshotPath, fullPage: true });

        return screenshotPath;
    }
}

module.exports = { AProcureNonRagSearchRelevancy };