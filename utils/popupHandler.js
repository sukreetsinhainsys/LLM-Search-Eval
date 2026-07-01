// popupHandler.js
async function handleReleasePopup(page) {
    const popup = page.locator('#imr-overlay, [role="dialog"][aria-modal="true"]').first();
    const closeBtn = page.locator('#imr-close, [aria-label="Close"], button:has(svg)').first();
    const exploreBtn = page.getByRole('button', { name: /Explore the new experience/i });

    try {
        // Wait briefly for the popup to appear, but don't fail if it never shows up
        await popup.waitFor({ state: 'visible', timeout: 5000 }).catch(() => {});

        if (await popup.isVisible().catch(() => false)) {
            // Try close button first
            if (await closeBtn.isVisible().catch(() => false)) {
                await closeBtn.click({ force: true }).catch(() => {});
            }

            // If still open, try the CTA button only if that is how your site dismisses it
            if (await popup.isVisible().catch(() => false) && await exploreBtn.isVisible().catch(() => false)) {
                await exploreBtn.click({ force: true }).catch(() => {});
            }

            // Final fallback: Escape key
            if (await popup.isVisible().catch(() => false)) {
                await page.keyboard.press('Escape').catch(() => {});
            }

            // Last resort: remove overlay from DOM
            if (await popup.isVisible().catch(() => false)) {
                await page.evaluate(() => {
                    document.querySelector('#imr-overlay')?.remove();
                    document.querySelector('[role="dialog"][aria-modal="true"]')?.remove();
                }).catch(() => {});
            }
        }
    } catch (e) {
        console.log(`Popup handler skipped: ${e.message}`);
    }
}

module.exports = { handleReleasePopup };