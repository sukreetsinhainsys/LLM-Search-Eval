const { test, expect } = require('@playwright/test');
const fs = require('fs');

test('capture all categories into JSON', async ({ page }) => {

  console.log("🚀 Starting Category Capture...");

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

  // -------------------------------
  // 📂 CAPTURE ALL CATEGORIES
  // -------------------------------
  console.log("📂 Capturing categories...");

  const categories = await page.locator('ul.categories_listing a').allTextContents();

  console.log(`📊 Total categories found: ${categories.length}`);

  // Clean data (remove extra spaces)
  const cleanCategories = categories.map(c => c.trim());

  // -------------------------------
  // 💾 SAVE JSON
  // -------------------------------
  fs.writeFileSync(
    'results/categories.json',
    JSON.stringify(cleanCategories, null, 2)
  );

  console.log("📁 Categories saved to results/categories.json");

  // -------------------------------
  // ✅ ASSERTION
  // -------------------------------
  expect(cleanCategories.length).toBeGreaterThan(0);
});