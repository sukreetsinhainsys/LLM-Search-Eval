const { expect } = require("@playwright/test");

exports.LoginPage = class LoginPage {

    constructor(page) {

        this.page = page;

        this.homeLoginButton = page.locator('a.im-btn.btn-outline-red.py-\\[6px\\].px-10:visible');

        this.usernameInput = page.locator("input[placeholder='Example@email.com']");

        this.passwordInput = page.locator("input[placeholder='At least 8 characters']");

        this.loginButton = page.getByText('Login', { exact: true });

        this.menuButton = page.locator("//i-lucide[@name='menu']//*[name()='svg']");

        this.logoutButton = page.getByRole('button', { name: 'Logout' });

        this.popupTitle = page.getByText('Stay in the know with InstantMarkets', { exact: true });

        this.dontAskAgainButton = page.getByText("Don't Ask Again");
    }

    async goToLoginPage() {

        await this.page.goto(process.env.BASE_URL);

        await this.usernameInput.waitFor({ state: "visible" });
    }

    async login(user) {

        await this.usernameInput.waitFor({ state: "visible" });

        await this.usernameInput.fill(user.email);

        await this.passwordInput.fill(user.password);

        await this.loginButton.click();

        await this.page.waitForTimeout(5000);

        await this.handlePopupAfterLogin();
    }

    async handlePopupAfterLogin() {
        await this.page.mouse.wheel(0, 1000);
        try {

            await this.popupTitle.waitFor({

                state: "visible",

                timeout: 5000
            });

            console.log("Popup appeared");

            await this.dontAskAgainButton.click();

            console.log("Popup closed");

        } catch (error) {

            console.log("Popup not displayed");
        }
    }

    async logout() {

        await this.menuButton.click();

        await this.logoutButton.click();

        await this.page.waitForTimeout(5000);

        await this.homeLoginButton.waitFor({ state: "visible" });

        await this.homeLoginButton.click();

        await this.usernameInput.waitFor({ state: "visible" });
    }
}