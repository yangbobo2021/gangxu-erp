# SPDX-FileCopyrightText: 2026 yangbobo2021 <95600496+yangbobo2021@users.noreply.github.com>
from playwright.sync_api import expect

from dev.journey import offered
from .browser import Browser


class CatalogDetails(Browser):
    def test_authorized_column_follows_the_current_offer(self):
        self.db(lambda: offered(self.people))
        self.login("zhou")
        self.p.locator(".record").filter(has_text="LC-184").click()
        self.button("采购比选")
        details = self.p.locator(".offer-fields")
        for code, price in [("A-71", "2.50 USD/kg"), ("B-29", "2.80 USD/kg")]:
            self.p.locator(f".offer[data-code='{code}']").click()
            details.locator("summary").click()
            expect(details.locator("dl")).to_be_visible()
            expect(details).to_contain_text("体积系数")
            expect(details).to_contain_text("6000 cm³/kg")
            expect(details).to_contain_text(price)
