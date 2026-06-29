const { test, expect } = require('@playwright/test');
const fs = require('fs');
const path = require('path');
const { AProcureNonRagSearchRelevancy } = require('./aProcureNonRagSearchRelevancy');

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

            scenarios.push({
                suite: suiteName,
                testCase: testCaseData.testCase,
                searchCategory: testCaseData.searchCategory,
                priority: testCaseData.priority,
                keyword: testCaseData.keyword,
                useLocation: Boolean(testCaseData.useLocation),
                location: testCaseData.location || '',
                esTitles: testCaseData.esTitles || []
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
    test('Capture top 10 opportunity titles for keyword and location searches', async ({ page }) => {
        test.setTimeout(30 * 60 * 1000);

        const inputJsonPath = process.env.INPUT_JSON || path.resolve('output', 'updated_users.json');
        const outputJsonPath = process.env.OUTPUT_JSON || path.resolve('output', 'aProcureOutputFolder', 'aprocure_non_rag_actual_titles.json');
        const envName = process.env.DATA_ENV || 'UAT';
        const suiteFilter = process.env.SUITE || '';

        const scenarios = loadSearchScenarios(inputJsonPath, envName, suiteFilter);

        expect(scenarios.length, 'No search scenarios found from JSON file').toBeGreaterThan(0);

        const aProcurePage = new AProcureNonRagSearchRelevancy(page);

        await aProcurePage.launchApplication();
        await aProcurePage.clickLoginButton();
        await aProcurePage.login('sukreet@instantmarkets.com', 'Welcome@12');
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

                results.push({
                    suite: scenario.suite,
                    testCase: scenario.testCase,
                    searchCategory: scenario.searchCategory,
                    priority: scenario.priority,
                    keyword: scenario.keyword,
                    useLocation: scenario.useLocation,
                    inputLocation: scenario.useLocation ? scenario.location : null,
                    selectedLocation: searchResult.selectedLocation || null,
                    url: searchResult.currentUrl,
                    top10Titles: searchResult.top10Titles,
                    titleCount: searchResult.titleCount,
                    noResultFound: searchResult.noResultFound,
                    noResultScreenshot: searchResult.noResultScreenshot,
                    esTitles: scenario.esTitles,
                    status: 'passed',
                    error: null,
                    capturedAt: new Date().toISOString()
                });
            } catch (error) {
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
                    top10Titles: [],
                    titleCount: 0,
                    esTitles: scenario.esTitles,
                    status: 'failed',
                    error: error.message,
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