exports.HomePage = class HomePage {

    constructor(page) {

        this.page = page;

        this.exploreNewExp = page.locator('#imr-cta').click();

        this.homeSearchBox = page.getByRole('main', { name: 'Market Discovery Search' }).locator('#keyword');

        this.locationFilter = page.locator("//input[@id='locationField']");

        this.homeSearchButton = page.getByRole('button', { name: 'AI Search Search' });

        this.searchResultTitles = page.locator("a[title] h2");

        this.searchResultDescriptions = page.locator("p.font-normal.text-im-text-gray");

        this.noRecordsFound = page.locator('h2:has-text("No records found")');

        this.zeroOpportunities = page.locator('text=Showing opportunities 0 - 0 of 0');

        this.loadingResults = page.locator('text=Finding best results...');
    }

    async searchKeyword(

        keyword,

        useLocation = false,

        location = null,

        testCase = "UNKNOWN"

    ) {
        console.log("Current URL:", this.page.url());
        await this.page.screenshot({ path: "debug.png", fullPage: true });

        await this.homeSearchBox.waitFor({
            state: "visible"
        });

        await this.homeSearchBox.fill(keyword);

        if (useLocation && location) {

            await this.locationFilter.fill(location);
        }

        await this.homeSearchButton.click();

        // robust polling-based wait
        // handles:
        // - slow API
        // - stuck loaders
        // - delayed rendering
        // - empty DOM states

        for (let i = 0; i < 30; i++) {

            const hasResults =
                await this.searchResultTitles.count() > 0;

            const noRecordsFound =
                await this.noRecordsFound.count() > 0;

            const zeroResults =
                await this.zeroOpportunities.count() > 0;

            const loaderVisible =
                await this.loadingResults.count() > 0;

            // SUCCESS CASE

            if (hasResults) {

                console.log(`Results found for: ${keyword}`);

                return true;
            }

            // EXPLICIT NO RESULTS

            if (noRecordsFound || zeroResults) {

                console.log(`No results found for: ${keyword}`);

                await this.page.screenshot({

                    path:
                        `output/${testCase}_` +
                        `${keyword.replace(/[^a-zA-Z0-9]/g, "_")}` +
                        `_NO_RESULTS.png`,

                    fullPage: true
                });

                return false;
            }

            // LOADER DISAPPEARED
            // give UI stabilization time

            if (!loaderVisible) {

                await this.page.waitForTimeout(3000);

                const finalResults =
                    await this.searchResultTitles.count() > 0;

                if (finalResults) {

                    console.log(`Results rendered after loader disappeared for: ${keyword}`);

                    return true;
                }
            }

            // wait before next polling cycle

            await this.page.waitForTimeout(1000);
        }

        // FINAL TIMEOUT CASE

        console.log(`Search timeout for: ${keyword}`);

        await this.page.screenshot({

            path:
                `output/${testCase}_` +
                `${keyword.replace(/[^a-zA-Z0-9]/g, "_")}` +
                `_TIMEOUT.png`,

            fullPage: true
        });

        return false;
    }

    async captureTop5Titles(keyword, testCase) {

        const titles = [];

        await this.searchResultTitles.first().waitFor({

            state: "visible",

            timeout: 15000
        });

        await this.page.screenshot({

            path:
                `output/${testCase}_` +
                `${keyword.replace(/[^a-zA-Z0-9]/g, "_")}.png`,

            fullPage: true
        });

        const count =
            await this.searchResultTitles.count();

        const limit =
            Math.min(count, 5);

        for (let i = 0; i < limit; i++) {

            const title =
                await this.searchResultTitles
                    .nth(i)
                    .textContent();

            titles.push(title.trim());
        }

        return titles;
    }

    async captureAllTitlesAndDescriptions(searchType, userId) {

        const titles = [];

        const descriptions = [];

        await this.searchResultTitles.first().waitFor({

            state: "visible",

            timeout: 15000
        });

        await this.page.screenshot({

            path: `screenshots/${userId}_${searchType}.png`,

            fullPage: true
        });

        const titleCount =
            await this.searchResultTitles.count();

        const descriptionCount =
            await this.searchResultDescriptions.count();

        for (let i = 0; i < titleCount; i++) {

            const title =
                await this.searchResultTitles
                    .nth(i)
                    .textContent();

            titles.push(title.trim());
        }

        for (let i = 0; i < descriptionCount; i++) {

            const description =
                await this.searchResultDescriptions
                    .nth(i)
                    .textContent();

            descriptions.push(description.trim());
        }

        return {

            titles,

            descriptions
        };
    }
    
}