const { test } = require("@playwright/test");

const { LoginPage } = require("../pages/login");

const { users } = require("../tests/chrisuser.js");

const { writeToExcel } = require("../utils/excelHelper.js");

const currentEnv = process.env.ENV || "UAT";

const userList = users[currentEnv].users;

test("Chris Requirement Automation", async ({ page }) => {

    const loginPage = new LoginPage(page);

    const finalResults = [];

    // =========================================
    // LOCATORS
    // =========================================

    const homeSearchBox =
        page.getByPlaceholder(
            'Ex: Construction, network equipment'
        ).first();

    // HOME PAGE SEARCH BUTTON (/home)

    const homePageSearchButton =
        page.locator(
            'button.rounded-xl.btn-red.default-search-row'
        );

    // SEARCH RESULT PAGE BUTTON (/q/)

    const resultPageSearchButton =
        page.locator(
            'button:has(img[alt="Search"])'
        );

    const searchResultTitles =
        page.locator("a[title] h2");

    const searchResultDescriptions =
        page.locator(
            "p.font-normal.text-im-text-gray"
        );

    const nextButton =
        page.locator(
            "button:has-text('Next')"
        );

    // MENU FLOW

    const menuButton =
        page.locator(
            "//i-lucide[@name='menu']//*[name()='svg']"
        );

    const startHereButton =
        page.locator(
            "(//a[normalize-space()='Start Here'])[1]"
        );

    const skipButton =
        page.locator(
            "//a[normalize-space()='Skip']"
        );

    // =========================================
    // LOOP USERS
    // =========================================

    for (let i = 0; i < userList.length; i++) {

        const user = userList[i];

        console.log(`\n================================`);
        console.log(`Executing User: ${user.email}`);
        console.log(`================================`);

        // =========================================
        // LOGIN
        // =========================================

        await loginPage.goToLoginPage();

        await loginPage.login(user);

        await page.waitForLoadState(
            "networkidle"
        );

        // =========================================
        // SEARCH 1 : SearchNames
        // =========================================

        console.log("Executing SearchNames");

        await homeSearchBox.waitFor({

            state: "visible",

            timeout: 30000
        });

        await homeSearchBox.click();

        await homeSearchBox.press("Control+A");

        await homeSearchBox.press("Backspace");

        await homeSearchBox.fill(
            user.searchNames
        );

        await page.waitForTimeout(2000);

        // CLICK HOME PAGE SEARCH BUTTON

        await homePageSearchButton.last().click({

            force: true,

            timeout: 30000
        });

        await page.waitForLoadState(
            "networkidle"
        );

        // WAIT BEFORE MENU ACTION

        await page.waitForTimeout(5000);

        // =========================================
        // MENU FLOW
        // =========================================

        console.log("Opening Menu");

        await menuButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await menuButton.click({

            force: true
        });

        await page.waitForTimeout(3000);

        console.log("Clicking Start Here");

        await startHereButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await startHereButton.click({

            force: true
        });

        await page.waitForTimeout(5000);

        console.log("Clicking Skip");

        await skipButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await skipButton.click({

            force: true
        });

        await page.waitForTimeout(3000);

        // =========================================
        // CAPTURE SEARCHNAMES RESULTS
        // =========================================

        let searchNamesTitles = [];

        let searchNamesDescriptions = [];

        let pageCount1 = 1;

        let hasNext1 = true;

        while (hasNext1) {

            console.log(
                `Capturing SearchNames Page ${pageCount1}`
            );

            await searchResultTitles.first().waitFor({

                state: "visible",

                timeout: 20000
            });

            const titles =
                await searchResultTitles
                    .allTextContents();

            const descriptions =
                await searchResultDescriptions
                    .allTextContents();

            titles.forEach(title => {

                searchNamesTitles.push(
                    title.trim()
                );
            });

            descriptions.forEach(description => {

                searchNamesDescriptions.push(
                    description.trim()
                );
            });

            await page.screenshot({

                path:
                    `output/${user.userId}_SearchNames_Page_${pageCount1}.png`,

                fullPage: true
            });

            const nextVisible =
                await nextButton.isVisible()
                    .catch(() => false);

            if (nextVisible) {

                const disabled =
                    await nextButton.isDisabled()
                        .catch(() => true);

                if (!disabled) {

                    console.log(
                        `Moving to SearchNames Page ${pageCount1 + 1}`
                    );

                    await nextButton.click({

                        force: true
                    });

                    await page.waitForLoadState(
                        "networkidle"
                    );

                    await page.waitForTimeout(4000);

                    pageCount1++;

                } else {

                    hasNext1 = false;
                }

            } else {

                hasNext1 = false;
            }
        }

        // =========================================
        // SEARCH 2 : SearchNames_OR
        // =========================================

        console.log("Executing SearchNames_OR");

        // SCROLL TO TOP

        await page.evaluate(() => {

            window.scrollTo(0, 0);
        });

        await page.waitForTimeout(4000);

        // CLEAR SEARCH BOX

        await homeSearchBox.waitFor({

            state: "visible",

            timeout: 30000
        });

        await homeSearchBox.click();

        await homeSearchBox.press("Control+A");

        await homeSearchBox.press("Backspace");

        await page.waitForTimeout(1000);

        // ENTER OR SEARCH

        await homeSearchBox.fill(
            user.searchNamesOR
        );

        await page.waitForTimeout(3000);

        // CLICK RESULT PAGE SEARCH BUTTON

        await resultPageSearchButton.first().click({

            force: true,

            timeout: 30000
        });

        await page.waitForLoadState(
            "networkidle"
        );

        // WAIT BEFORE MENU ACTION

        await page.waitForTimeout(5000);

        // =========================================
        // MENU FLOW AGAIN
        // =========================================

        console.log("Opening Menu");

        await menuButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await menuButton.click({

            force: true
        });

        await page.waitForTimeout(3000);

        console.log("Clicking Start Here");

        await startHereButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await startHereButton.click({

            force: true
        });

        await page.waitForTimeout(5000);

        console.log("Clicking Skip");

        await skipButton.waitFor({

            state: "visible",

            timeout: 30000
        });

        await skipButton.click({

            force: true
        });

        await page.waitForTimeout(3000);

        // =========================================
        // CAPTURE SEARCHOR RESULTS
        // =========================================

        let searchORTitles = [];

        let searchORDescriptions = [];

        let pageCount2 = 1;

        let hasNext2 = true;

        while (hasNext2) {

            console.log(
                `Capturing SearchOR Page ${pageCount2}`
            );

            await searchResultTitles.first().waitFor({

                state: "visible",

                timeout: 20000
            });

            const titles =
                await searchResultTitles
                    .allTextContents();

            const descriptions =
                await searchResultDescriptions
                    .allTextContents();

            titles.forEach(title => {

                searchORTitles.push(
                    title.trim()
                );
            });

            descriptions.forEach(description => {

                searchORDescriptions.push(
                    description.trim()
                );
            });

            await page.screenshot({

                path:
                    `output/${user.userId}_SearchOR_Page_${pageCount2}.png`,

                fullPage: true
            });

            const nextVisible =
                await nextButton.isVisible()
                    .catch(() => false);

            if (nextVisible) {

                const disabled =
                    await nextButton.isDisabled()
                        .catch(() => true);

                if (!disabled) {

                    console.log(
                        `Moving to SearchOR Page ${pageCount2 + 1}`
                    );

                    await nextButton.click({

                        force: true
                    });

                    await page.waitForLoadState(
                        "networkidle"
                    );

                    await page.waitForTimeout(4000);

                    pageCount2++;

                } else {

                    hasNext2 = false;
                }

            } else {

                hasNext2 = false;
            }
        }

        // =========================================
        // STORE RESULTS
        // =========================================

        finalResults.push({

            firstName: user.firstName,

            lastName: user.lastName,

            companyName: user.companyName,

            companyURL: user.companyURL,

            userId: user.userId,

            categoryCount: user.categoryCount,

            email: user.email,

            searchNames: user.searchNames,

            searchNamesOR: user.searchNamesOR,

            SearchNames_title:
                searchNamesTitles.join(" | "),

            SearchNames_description:
                searchNamesDescriptions.join(" | "),

            SearchNames_OR_title:
                searchORTitles.join(" | "),

            SearchNames_OR_description:
                searchORDescriptions.join(" | ")
        });

        console.log(
            `Completed User: ${user.email}`
        );

        // =========================================
        // LOGOUT
        // =========================================

        await loginPage.logout();

        await page.waitForTimeout(4000);
    }

    // =========================================
    // WRITE EXCEL
    // =========================================

    writeToExcel(finalResults);

    console.log("\n================================");
    console.log("Excel Report Generated");
    console.log("================================");
});