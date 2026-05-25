const { test } = require('@playwright/test');
const fs = require('fs');

const BASE_URL = 'https://uat.instantmarkets.com';

//  Change keyword here OR pass via env
const keyword = process.env.KEYWORD || 'lighting controls';

// -------------------------------
//  FORMAT FILE NAME
// -------------------------------
function formatKeyword(name) {
    return name.replace(/\s+/g, '').toLowerCase();
}

// -------------------------------
//  STREAM PARSER
// -------------------------------
async function parseStream(response) {
    const text = await response.text();
    const lines = text.split('\n');

    const messages = [];

    for (const line of lines) {
        if (!line.trim()) continue;

        try {
            messages.push(JSON.parse(line));
        } catch {
            console.log(" Skipping bad JSON line");
        }
    }

    return messages;
}

// -------------------------------
//  MAIN TEST
// -------------------------------
test(' STREAM + UI + MISSING (FINAL COMPLETE)', async ({ page }) => {

    console.log("\n🚀 TEST STARTED\n");

    const fileKey = formatKeyword(keyword);

    // -------------------------------
    //  LOGIN
    // -------------------------------
    await page.goto(`${BASE_URL}/signin`);

    await page.fill('input[type="email"]', 'testing+42476@instantmarkets.com');
    await page.fill('input[type="password"]', 'kq77LrIea6');

    await page.click('button:has-text("Login")');
    await page.waitForURL('**/home');

    console.log(" LOGIN SUCCESS\n");

    // -------------------------------
    //  SEARCH
    // -------------------------------
    console.log(` Searching: ${keyword}`);

    await page.getByPlaceholder('Ex: Construction, network equipment')
        .first()
        .fill(keyword);

    const [response] = await Promise.all([
        page.waitForResponse(res =>
            res.url().includes('/rag/search/multi/stream') &&
            res.status() === 200
        ),
        page.locator('button.rounded-xl.btn-red.default-search-row').click()
    ]);

    console.log(" STREAM CAPTURED\n");

    // -------------------------------
    //  PARSE STREAM
    // -------------------------------
    const messages = await parseStream(response);

    // -------------------------------
    //  CLASSIFICATION
    // -------------------------------
    const classification = messages.find(m => m.type === 'classification');

    // -------------------------------
    //  ALL RESULTS (100)
    // -------------------------------
    const allMap = new Map();

    messages
        .filter(m => m.type === 'batch' && m.stage === 'judged')
        .forEach(batch => {
            batch.results.forEach(r => {
                allMap.set(r.id, {
                    id: r.id,
                    title: r.meta?.title,
                    agency: r.meta?.agency,
                    score: r.score,
                    combined_score: r.combined_score,
                    llm_score: r.llm_score,
                    llm_reasoning: r.llm_reasoning,
                    distance: r.dist,
                    url: r.meta?.instantmarkets_url
                });
            });
        });

    const allResults = Array.from(allMap.values());
    console.log(` TOTAL STREAM RESULTS: ${allResults.length}`);

    // -------------------------------
    //  UI RESULTS (DETAILS → 19)
    // -------------------------------
    let uiBids = [];

    const detailsBlock = messages.find(m => m.type === 'details');

    if (detailsBlock) {
        uiBids = detailsBlock.details.map(b => {

            const scored = allMap.get(b.docID) || {};

            return {
                id: b.docID,
                title: b.title,
                description: b.description,
                agency: b.name,
                link: b.linkURL,

                //  MERGED SCORING
                score: scored.score || null,
                combined_score: scored.combined_score || null,
                llm_score: scored.llm_score || null,
                llm_reasoning: scored.llm_reasoning || null,
                distance: scored.distance || null
            };
        });
    }

    console.log(` UI BIDS: ${uiBids.length}`);

    // -------------------------------
    //  FIND NOT ON UI
    // -------------------------------
    const uiIds = new Set(uiBids.map(b => b.id));

    const missingBids = allResults.filter(r => !uiIds.has(r.id));

    console.log(` NOT ON UI: ${missingBids.length}`);

    // -------------------------------
    //  FILTER HIGH SCORE
    // -------------------------------
    const MIN_SCORE = 7;

    const highScoreMissing = missingBids.filter(
        b => b.llm_score !== null && b.llm_score >= MIN_SCORE
    );

    console.log(` HIGH SCORE MISSING: ${highScoreMissing.length}`);

    // -------------------------------
    //  SAVE FILES
    // -------------------------------

    // FULL STREAM
    fs.writeFileSync(
        `results/${fileKey}_streamFULL.json`,
        JSON.stringify(messages, null, 2)
    );

    // UI FILE (ENRICHED)
    fs.writeFileSync(
        `results/${fileKey}_bidsOnUI.json`,
        JSON.stringify({
            keyword,
            classification,
            totalUI: uiBids.length,
            bids: uiBids
        }, null, 2)
    );

    // NOT ON UI FILE (WITH SCORING)
    fs.writeFileSync(
        `results/${fileKey}_bidsNotOnUI.json`,
        JSON.stringify({
            keyword,
            classification,
            totalMissing: missingBids.length,
            highScoreCount: highScoreMissing.length,
            threshold: MIN_SCORE,
            bids: highScoreMissing
        }, null, 2)
    );

    console.log("\n FILES CREATED:");
    console.log(`👉 ${fileKey}_streamFULL.json`);
    console.log(`👉 ${fileKey}_bidsOnUI.json`);
    console.log(`👉 ${fileKey}_bidsNotOnUI.json`);

    // -------------------------------
    //  DEBUG TOP MISSING
    // -------------------------------
    console.log("\n TOP HIGH SCORE (NOT ON UI):\n");

    highScoreMissing
        .sort((a, b) => b.llm_score - a.llm_score)
        .slice(0, 5)
        .forEach((b, i) => {
            console.log(`${i + 1}. ${b.title} | LLM Score: ${b.llm_score}`);
        });

    console.log("\n TEST COMPLETED\n");
});