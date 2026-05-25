const { test } = require("@playwright/test");

const { LoginPage } = require("../pages/login");

const { HomePage } = require("../pages/homePage");

const { users } = require("../testData/user");

const { writeResultsToJson } = require("../utils/jsonHelper");

const currentEnv = process.env.ENV || "UAT";

console.log("Current Env:", currentEnv);

const userList = [
    ...users[currentEnv].s1,
    ...users[currentEnv].s2,
    ...users[currentEnv].s3,
    ...users[currentEnv].s4,
    ...users[currentEnv].s5
];

for (const user of userList) {

    test(`${user.testCase} - ${user.keyword}`, async ({ page }) => {

        const loginPage = new LoginPage(page);

        const homePage = new HomePage(page);

        console.log(`Executing: ${user.testCase}`);

        await loginPage.goToLoginPage();

        await loginPage.login(user);

        console.log(`Searching Keyword: ${user.keyword}`);

        const hasSearchResults =
            await homePage.searchKeyword(

                user.keyword,

                user.useLocation,

                user.location,

                user.testCase

            );

        let titles = [];

        if (hasSearchResults) {

            titles =
                await homePage.captureTop5Titles(
                    user.keyword,
                    user.testCase
                );

        } else {

            titles = ["NO_RESULTS_FOUND"];
        }

        const result = {

            testCase: user.testCase,

            environment: currentEnv,

            user: user.email,

            company: user.company,

            personaType: user.personaType,

            searchCategory: user.searchCategory,

            personaDescription: user.personaDescription,

            keyword: user.keyword,

            location: user.location,

            expectedPersonaContext: user.expectedPersonaContext,

            testNotes: user.testNotes,

            priority: user.priority,

            titles: titles
        };

        const safeKeyword = user.keyword
            .replace(/[^a-zA-Z0-9]/g, "_");

        const fileName =
            `${user.testCase}_${safeKeyword}`;

        writeResultsToJson(fileName, result);

        console.log(`${fileName}.json created`);

        await loginPage.logout();
    });
}