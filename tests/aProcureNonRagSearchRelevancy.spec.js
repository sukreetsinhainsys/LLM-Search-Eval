const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');
const { AProcureNonRagSearchRelevancy } = require('./aProcureNonRagSearchRelevancy');

function getS1CaseNumber(suiteName, testCase) {
    const combined = `${suiteName || ''} ${testCase || ''}`;

    if (!/\bS\s*0*1\b/i.test(combined)) return null;

    let match = combined.match(/\bS\s*0*1\s*[-_ ]+(?:TC\s*[-_ ]*)?0*(\d{1,3})\b/i);

    if (!match) {
        match = String(testCase || '').match(/\bTC\s*[-_ ]*0*(\d{1,3})\b/i);
    }

    if (!match) {
        match = String(testCase || '').match(/^\s*0*(\d{1,3})\b/);
    }

    return match ? Number(match[1]) : null;
}

function shouldRunS1To15(suiteName, testCase) {
    const caseNumber = getS1CaseNumber(suiteName, testCase);
    return caseNumber >= 1 && caseNumber <= 15;
}

function loadSearchScenarios(inputJsonPath, envName = 'UAT', suiteFilter = '') {
    const rawData = JSON.parse(fs.readFileSync(inputJsonPath, 'utf-8'));
    const envData = rawData[envName] || rawData;

    const allowedSuites = suiteFilter
        ? suiteFilter.split(',').map(s => s.trim().toLowerCase())
        : [];

    const scenarios = [];

    for (const [suiteName, suiteCases] of Object.entries(envData)) {
        if (!Array.isArray(suiteCases)) continue;

        if (allowedSuites.length && !allowedSuites.includes(suiteName.toLowerCase())) {
            continue;
        }

        for (const testCaseData of suiteCases) {
            if (!testCaseData.keyword) continue;

            if (!shouldRunS1To15(suiteName, testCaseData.testCase)) {
                continue;
            }

            scenarios.push({
                suite: suiteName,
                testCase: testCaseData.testCase,
                searchCategory: testCaseData.searchCategory,
                priority: testCaseData.priority,
                keyword: testCaseData.keyword,
                useLocation: Boolean(testCaseData.useLocation),
                location: testCaseData.location || ''
            });
        }
    }

    return scenarios;
}

function writeJsonFile(filePath, data) {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, JSON.stringify(data, null, 2));
}

test.describe('aProcure Non-RAG Search Relevancy', () => {
    test('Capture top 10 opportunity title and description from UI', async ({ page }) => {
        test.setTimeout(60 * 60 * 1000);

        const inputJsonPath = process.env.INPUT_JSON || path.resolve('output', 'updated_users.json');
        const outputJsonPath = process.env.OUTPUT_JSON || path.resolve('output', 'aProcureOutputFolder', 'aprocure_non_rag_actual_results.json');
        const envName = process.env.DATA_ENV || 'UAT';
        const suiteFilter = process.env.SUITE || '';

        const username = process.env.APROCURE_USERNAME || process.env.EMAIL || 'sukreet@instantmarkets.com';
        const password = process.env.APROCURE_PASSWORD || process.env.PASSWORD || 'Welcome@12';

        const scenarios = loadSearchScenarios(inputJsonPath, envName, suiteFilter);

        expect(scenarios.length, 'No S1-01 to S1-15 search scenarios found from JSON file').toBeGreaterThan(0);

        const aProcurePage = new AProcureNonRagSearchRelevancy(page);

        await aProcurePage.launchApplication();
        await aProcurePage.clickLoginButton();
        await aProcurePage.login(username, password);
        await aProcurePage.verifyHomePageText();

        const results = [];
        const failedCases = [];

        for (const scenario of scenarios) {
            console.log(`Running ${scenario.testCase} | Keyword: ${scenario.keyword} | Location: ${scenario.useLocation ? scenario.location : 'No location'}`);

            try {
                const searchResult = await aProcurePage.searchKeywordAndLocation({
                    testCase: scenario.testCase,
                    keyword: scenario.keyword,
                    useLocation: scenario.useLocation,
                    location: scenario.location
                });

                const resultObject = {
                    suite: scenario.suite,
                    testCase: scenario.testCase,
                    searchCategory: scenario.searchCategory,
                    priority: scenario.priority,
                    keyword: scenario.keyword,
                    useLocation: scenario.useLocation,
                    inputLocation: scenario.useLocation ? scenario.location : null,
                    selectedLocation: searchResult.selectedLocation || null,
                    url: searchResult.currentUrl,

                    top10Results: searchResult.top10Results,
                    resultCount: searchResult.resultCount,

                    noResultFound: searchResult.noResultFound,
                    noResultScreenshot: searchResult.noResultScreenshot,

                    status: 'passed',
                    error: null,
                    errorScreenshot: null,
                    capturedAt: new Date().toISOString()
                };

                results.push(resultObject);
            } catch (error) {
                const errorScreenshot = await aProcurePage.captureErrorScreenshot(scenario.testCase, scenario.keyword);

                const failedResult = {
                    suite: scenario.suite,
                    testCase: scenario.testCase,
                    searchCategory: scenario.searchCategory,
                    priority: scenario.priority,
                    keyword: scenario.keyword,
                    useLocation: scenario.useLocation,
                    inputLocation: scenario.useLocation ? scenario.location : null,
                    selectedLocation: null,
                    url: page.url(),

                    top10Results: [],
                    resultCount: 0,

                    noResultFound: false,
                    noResultScreenshot: null,

                    status: 'failed',
                    error: error.message,
                    errorScreenshot,
                    capturedAt: new Date().toISOString()
                };

                results.push(failedResult);
                failedCases.push(failedResult);

                console.log(`FAILED ${scenario.testCase}: ${error.message}`);
            }

            writeJsonFile(outputJsonPath, results);
        }

        console.log(`Output written to: ${outputJsonPath}`);

        if (failedCases.length > 0) {
            console.log(`Completed with ${failedCases.length} failed cases. Check output JSON for details.`);
        }
    });
});