const { test } = require('@playwright/test');
const fs = require('fs');

const BASE_URL = 'https://uat.instantmarkets.com';

// 📂 Load keywords
const keywords = JSON.parse(
  fs.readFileSync('results/Keyword.json', 'utf-8')
);

// -------------------------------
// 🧠 STRICT RAG DETECTION
// -------------------------------
async function checkRAG(page) {
  try {
    const rag = page.locator('div:text("Expert AI Insights")').first();

    await rag.waitFor({
      state: 'visible',
      timeout: 5000
    });

    return true;
  } catch {
    return false;
  }
}

test('🔥 RAG vs NON-RAG UI Validation (FINAL CLEAN)', async ({ page }) => {

  console.log("\n🚀 TEST STARTED\n");

  // -------------------------------
  // 🔐 LOGIN
  // -------------------------------
  await page.goto(`${BASE_URL}/signin`);

  await page.fill('input[type="email"]', 'testing+146543@instantmarkets.com');
  await page.fill('input[type="password"]', 'Welcome@12');

  await page.click('button:has-text("Login")');
  await page.waitForURL('**/home');

  console.log("✅ LOGIN SUCCESS\n");

  const results = [];

  // -------------------------------
  // 🔍 FIRST SEARCH (HOME)
  // -------------------------------
  const firstKeyword = keywords[0];

  console.log(`🔍 First Search (Home): ${firstKeyword}`);

  await page.getByPlaceholder('Ex: Construction, network equipment')
    .first()
    .fill(firstKeyword);

  await page.locator('button.rounded-xl.btn-red.default-search-row').click();

  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(800);

  let isRAG = await checkRAG(page);

  console.log(`➡️ Result: ${isRAG ? 'RAG' : 'NON-RAG'}\n`);

  results.push({
    keyword: firstKeyword,
    type: isRAG ? 'RAG' : 'NON-RAG'
  });

  // -------------------------------
  // 🔁 NEXT SEARCHES (RESULT PAGE)
  // -------------------------------
  const resultSearchBox = page.locator('#keyword:visible').first();
  const resultSearchButton = page.locator('button:has(img[alt="Search"])').first();

  for (let i = 1; i < keywords.length; i++) {

    const keyword = keywords[i];
    console.log(`🔍 Next Search: ${keyword}`);

    await resultSearchBox.waitFor({ state: 'visible' });

    // clear input properly
    await resultSearchBox.click();
    await resultSearchBox.press('Control+A');
    await resultSearchBox.press('Backspace');

    // type new keyword
    await resultSearchBox.fill(keyword);

    // click search ONCE
    await resultSearchButton.click();

    // wait for UI update
    await page.waitForLoadState('networkidle');

    // small stabilization (important)
    await page.waitForTimeout(10000);

    // check RAG
    isRAG = await checkRAG(page);

    console.log(`➡️ Result: ${isRAG ? 'RAG' : 'NON-RAG'}\n`);

    results.push({
      keyword,
      type: isRAG ? 'RAG' : 'NON-RAG'
    });
  }

  // -------------------------------
  // 📊 SUMMARY
  // -------------------------------
  console.log("\n📊 FINAL SUMMARY\n");

  const nonRag = results.filter(r => r.type === 'NON-RAG');

  console.log("❌ NON-RAG KEYWORDS:");
  nonRag.forEach(r => console.log(`- ${r.keyword}`));

  console.log("\n✅ RAG KEYWORDS:");
  results
    .filter(r => r.type === 'RAG')
    .forEach(r => console.log(`- ${r.keyword}`));

  // -------------------------------
  // 💾 SAVE OUTPUT
  // -------------------------------
  fs.writeFileSync(
    'results/rag_ui_results.json',
    JSON.stringify(results, null, 2)
  );

  console.log("\n💾 Results saved → results/rag_ui_results.json\n");

});