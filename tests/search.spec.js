const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('capture results for multiple random keywords (FINAL)', async ({ page }) => {

  const MAX_PAGES = 5;
  const KEYWORD_COUNT = 5;

  console.log("🚀 Starting test...");

  // -------------------------------
  // 📂 READ KEYWORDS
  // -------------------------------
  const keywords = JSON.parse(fs.readFileSync('results/keyword.json', 'utf-8'));

  if (!keywords.length) {
    throw new Error("❌ keyword.json is empty");
  }

  // 🎯 RANDOM UNIQUE KEYWORDS
  const shuffled = [...keywords].sort(() => 0.5 - Math.random());
  const selectedKeywords = shuffled.slice(0, KEYWORD_COUNT);

  console.log("🎯 Selected Keywords:", selectedKeywords);

  // -------------------------------
  // 🔐 LOGIN
  // -------------------------------
  await page.goto("https://www.instantmarkets.com/signin");

  await page.fill('input[type="email"]', 'sukreet@instantmarkets.com');
  await page.fill('input[type="password"]', 'Welcome@12');

  console.log("🔐 Logging in...");
  await page.click('button:has-text("Login")');

  await page.waitForURL('**/home');
  console.log("✅ Login successful");

  const nextButton = page.getByRole('button', { name: 'Next' });

  // -------------------------------
  // 🔁 LOOP KEYWORDS
  // -------------------------------
  for (let i = 0; i < selectedKeywords.length; i++) {

    const keyword = selectedKeywords[i];

    console.log(`\n==============================`);
    console.log(`🔍 Searching for: ${keyword}`);
    console.log(`==============================`);

    const allResults = [];

    let firstResponse;

    // -------------------------------
    // 🔍 FIRST SEARCH (HOME)
    // -------------------------------
    if (i === 0) {

      const homeSearchBox = page.getByPlaceholder('Ex: Construction, network equipment').first();
      const homeSearchButton = page.locator('button.rounded-xl.btn-red.default-search-row');

      [firstResponse] = await Promise.all([
        page.waitForResponse(res =>
          res.url().includes('/api/v2/opp/searchOnWeb2') &&
          res.request().method() === 'POST'
        ),
        homeSearchBox.fill(keyword).then(() => homeSearchButton.click())
      ]);

    } else {

      // -------------------------------
      // 🔍 TOP SEARCH BAR
      // -------------------------------
      const topSearchBox = page.locator('#keyword');

      await topSearchBox.fill('');
      await topSearchBox.fill(keyword);

      [firstResponse] = await Promise.all([
        page.waitForResponse(res =>
          res.url().includes('/api/v2/opp/searchOnWeb2') &&
          res.request().method() === 'POST'
        ),
        topSearchBox.press('Enter')   // 🔥 more stable than click
      ]);
    }

    let response = firstResponse;
    let pageCount = 1;

    // -------------------------------
    // 🔁 PAGINATION
    // -------------------------------
    while (pageCount <= MAX_PAGES) {

      console.log(`📄 Page ${pageCount}`);

      const body = await response.json();
      const opps = body?.response?.opps || [];

      console.log(`📊 Results: ${opps.length}`);

      opps.forEach((opp) => {

        const title = opp.title || "No title";
        let summary = "No summary";

        const additionalFields = opp.additionalFields || [];

        for (const field of additionalFields) {
          if (field.name === "summary" && field.value?.length > 0) {
            summary = field.value[0];
            break;
          }
        }

        // 🔥 IMPORTANT FIX → ADD QUERY
        allResults.push({
          title,
          description: summary,
          query: keyword   // ✅ CRITICAL
        });

        console.log(`Result ${allResults.length}: ${title}`);
      });

      if (pageCount === MAX_PAGES) break;

      const isNextVisible = await nextButton.isVisible().catch(() => false);
      const isNextEnabled = await nextButton.isEnabled().catch(() => false);

      if (!isNextVisible || !isNextEnabled) {
        console.log("🚫 No more pages");
        break;
      }

      console.log("➡️ Clicking Next...");

      const [nextResponse] = await Promise.all([
        page.waitForResponse(res =>
          res.url().includes('/api/v2/opp/searchOnWeb2') &&
          res.request().method() === 'POST'
        ),
        nextButton.click()
      ]);

      response = nextResponse;
      pageCount++;

      await page.waitForTimeout(700);
    }

    // -------------------------------
    // 💾 SAVE FILE PER KEYWORD
    // -------------------------------
    const safeKeyword = keyword.replace(/[^a-z0-9]/gi, '_').toLowerCase();
    const filePath = `results/${safeKeyword}.json`;

    fs.writeFileSync(
      filePath,
      JSON.stringify(allResults, null, 2)
    );

    console.log(`📁 Saved: ${filePath}`);
    console.log(`🔥 Total results: ${allResults.length}`);
  }

  console.log("\n✅ ALL KEYWORDS PROCESSED");

  expect(true).toBeTruthy();
});