#!/usr/bin/env python3
"""Optional headless test of the collector UI through its actual CLI server."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    from playwright.sync_api import sync_playwright, expect
    with tempfile.TemporaryDirectory(prefix="garage-collector-ui-") as directory:
        process = subprocess.Popen([sys.executable, "-m", "leonida_garage", "--data-dir", directory, "serve", "--port", "0"], cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            match = re.search(r"Open: (http://127\.0\.0\.1:\d+/)#token=(\S+)", "".join(process.stdout.readline() for _ in range(4)))
            if not match: raise RuntimeError("CLI server did not start")
            base, token = match.groups()
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("GARAGE_CHROMIUM", "/usr/bin/chromium"), headless=True,
                    args=["--no-sandbox", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--no-first-run"])
                context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
                remote, errors, unexpected_dialogs = [], [], []
                def route(route):
                    if route.request.url.startswith(base): route.continue_()
                    else: remote.append(route.request.url); route.abort()
                context.route("**/*", route)
                page = context.new_page(); page.on("pageerror", lambda error: errors.append(str(error)))
                def dialog_handler(dialog):
                    if dialog.message.startswith("Discard unsaved"): dialog.accept()
                    else: unexpected_dialogs.append(dialog.message); dialog.dismiss()
                page.on("dialog", dialog_handler)
                page.goto(base + "#token=" + token); expect(page.locator("#status")).to_contain_text("integrity ok")
                page.keyboard.press("Tab"); expect(page.get_by_role("link", name="Skip to collection workspace")).to_be_focused()
                page.keyboard.press("Enter"); expect(page.locator("#main")).to_be_focused()
                for name, capacity in [("Studio & storage", "2"), ("Weekend garage", "1")]:
                    page.locator('#garageForm [name="garageName"]').fill(name)
                    page.locator('#garageForm [name="capacity"]').fill(capacity)
                    page.locator('#garageForm [name="location"]').fill("Original user description")
                    page.locator("#garageForm").get_by_role("button", name="Save garage", exact=True).click()
                    expect(page.locator("#message")).to_contain_text("Saved garage locally")
                    if name.startswith("Studio"): page.locator("#newGarage").click()
                page.locator('#catalogForm [name="catalogName"]').fill("Original model family")
                page.locator('#catalogForm [name="manufacturer"]').fill("Original maker")
                page.locator('#catalogForm [name="catalogTags"]').fill("rare, touring")
                page.locator('#catalogForm [name="catalogNotes"]').fill('<img src="https://example.invalid/steal" onerror="alert(1)">')
                for name in ("Touring", "Sport"):
                    page.locator("#addVariant").click(); page.locator('#variantRows [data-role="name"]').last.fill(name)
                page.locator("#catalogForm").get_by_role("button", name="Save catalog model", exact=True).click()
                expect(page.locator("#message")).to_contain_text("Saved catalog locally")
                assert page.locator("img").count() == 0
                for index, (name, variant) in enumerate([("Collector Roadster", "Touring"), ("Collector Coupe", "Sport")]):
                    if index: page.locator("#newVehicle").click()
                    page.get_by_label("Name", exact=True).fill(name)
                    page.get_by_label("Collection state").select_option("owned")
                    page.get_by_label("Model or personal identifier").fill("My personal model label")
                    page.get_by_label("Tags (comma separated)", exact=True).fill("rare, touring")
                    page.get_by_label("Notes and sightings").fill("First owner manual note")
                    page.locator("#vehicleCatalog").select_option(label="Original maker · Original model family")
                    page.locator("#vehicleVariant").select_option(label=variant)
                    page.locator("#vehicleGarage").select_option(label="Studio & storage")
                    page.locator("#nextFreeSlot").click(); expect(page.locator("#vehicleSlot")).to_have_value(str(index+1))
                    if index == 0:
                        page.locator("#addCustomization").click(); page.locator('#customization [data-role="key"]').fill("paint"); page.locator('#customization [data-role="value"]').fill("green")
                        page.locator("#addLoadout").click(); page.locator('#loadouts [data-role="name"]').fill("Weekend")
                        page.locator("#loadouts").get_by_role("button", name="+ Setting", exact=True).click()
                        page.locator('#loadouts [data-role="key"]').fill("paint"); page.locator('#loadouts [data-role="value"]').fill("red")
                        touring_id = page.locator("#vehicleVariant").input_value()
                    page.locator("#save").click(); expect(page.locator("#message")).to_contain_text("Saved locally")
                expect(page.locator("#garageCards")).to_contain_text("2 / 2 reserved")
                page.locator("#garageCards").get_by_role("button", name="Edit Studio & storage", exact=True).click()
                page.locator('#garageForm [name="capacity"]').fill("1")
                page.locator("#garageForm").get_by_role("button", name="Save garage", exact=True).click()
                expect(page.locator("#message")).to_contain_text("exceeds capacity"); expect(page.locator("#message")).to_be_focused()
                page.locator('#garageForm [name="capacity"]').fill("2")
                page.locator("#garageForm").get_by_role("button", name="Save garage", exact=True).click(); expect(page.locator("#message")).to_contain_text("Saved garage locally")
                page.locator("#catalogCards").get_by_role("button", name="Edit Original model family", exact=True).click()
                page.locator("#variantRows > div").first.get_by_role("button", name="Remove variant").click()
                page.locator("#catalogForm").get_by_role("button", name="Save catalog model", exact=True).click(); expect(page.locator("#message")).to_contain_text("catalog/variant reference")
                page.locator("#newCatalog").click()
                page.locator("#catalogCards").get_by_role("button", name="Edit Original model family", exact=True).click()
                page.locator('#catalogForm [name="catalogName"]').fill("Renamed model family")
                page.locator('#variantRows [data-role="name"]').first.fill("Touring Plus")
                page.locator("#catalogForm").get_by_role("button", name="Save catalog model", exact=True).click(); expect(page.locator("#message")).to_contain_text("revision 2")
                page.locator("#vehicleList").get_by_role("button", name=re.compile("Collector Roadster")).click()
                expect(page.locator("#vehicleVariant")).to_have_value(touring_id)
                expect(page.get_by_label("Model or personal identifier")).to_have_value("My personal model label")
                page.locator("#newVehicle").click(); page.get_by_label("Name", exact=True).fill("Collector wishlist")
                page.get_by_label("Tags (comma separated)", exact=True).fill("rare")
                page.locator('#vehicleForm [name="favorite"]').check(); page.locator("#save").click(); expect(page.locator("#status")).to_contain_text("3 vehicles")
                page.get_by_text("More filters & sorting", exact=True).click()
                page.locator("#garageFilter").select_option(label="Studio & storage"); expect(page.locator("#count")).to_have_text("(2/3)")
                page.locator("#stateFilter").select_option("desired"); expect(page.locator("#vehicleList")).to_contain_text("No matching vehicles")
                page.locator("#garageFilter").select_option(""); page.locator("#favoritesFilter").check(); expect(page.locator("#count")).to_have_text("(1/3)")
                page.locator("#favoritesFilter").uncheck(); page.locator("#stateFilter").select_option(""); page.locator("#tagFilter").fill("RARE"); expect(page.locator("#count")).to_have_text("(3/3)")
                page.locator("#tagFilter").fill("")
                page.locator("#compareLeft").select_option(label="Collector Roadster"); page.locator("#compareRight").select_option(label="Collector Roadster")
                page.locator("#compareRightPreset").select_option(label="Weekend"); page.locator("#compare").click()
                expect(page.locator("#comparison")).to_contain_text("settings.paint"); expect(page.locator("#comparison")).to_contain_text('"red"')
                page.locator("#vehicleList").get_by_role("button", name=re.compile("Collector Roadster")).click()
                page.get_by_label("Notes and sightings").fill("Reviewed second note"); page.locator("#reviewChanges").click(); expect(page.locator("#changeReview")).to_be_visible()
                page.get_by_label("Notes and sightings").fill("Reviewed final note"); expect(page.locator("#changeReview")).to_be_hidden()
                page.locator("#reviewChanges").click(); page.locator("#applyChange").click(); expect(page.locator("#message")).to_contain_text("Reviewed change saved · revision 2")
                if page.locator("#historySection").get_attribute("open") is None: page.locator("#historySection > summary").click()
                page.locator("#history > details").last.locator("summary").click()
                page.locator("#history > details").last.get_by_role("button", name="Review restoring this version", exact=True).click()
                expect(page.locator("#changeReview")).to_be_visible(); page.locator("#applyChange").click(); expect(page.locator("#message")).to_contain_text("revision 3")
                expect(page.get_by_label("Notes and sightings")).to_have_value("First owner manual note")
                page.get_by_text("Adapter contract · synthetic preview only", exact=True).click(); page.locator("#adapterExample").click(); page.locator("#adapterPreview").click()
                expect(page.locator("#adapterDecisions")).to_contain_text("unmatched"); page.locator("#adapterDecisions select").select_option("investigate")
                before = context.request.get(base + "api/vehicles", headers={"Authorization": "Bearer " + token}).json()
                with page.expect_download() as download: page.locator("#adapterReview").click()
                report_path = Path(directory) / "review.json"; download.value.save_as(report_path); report = json.loads(report_path.read_text())
                assert not report["mutation_available"] and report["rows"][0]["decision"] == "investigate"
                assert context.request.get(base + "api/vehicles", headers={"Authorization": "Bearer " + token}).json() == before
                for width in (320,390,768,1440):
                    page.set_viewport_size({"width": width, "height": 900})
                    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), f"Layout overflow at {width}px"
                unlabeled = page.locator("input,select,textarea").evaluate_all("els => els.filter(e => e.offsetParent !== null && !e.labels?.length && !e.getAttribute('aria-label') && !e.getAttribute('aria-labelledby')).map(e => e.id || e.name)")
                assert not unlabeled, f"Unlabeled controls: {unlabeled}"
                assert not remote and not errors and not unexpected_dialogs, (remote, errors, unexpected_dialogs)
                print("PASS: real collector UI garages/capacity/catalog/variant identity/filters/dashboard/compare/reviewed undo/read-only report; keyboard skip link, control labels, stored-text injection and 320–1440px layouts; no JS errors or remote page requests")
                print("Chromium: " + browser.version)
                context.close(); browser.close()
        finally:
            process.terminate(); _, stderr = process.communicate(timeout=10)
            if stderr: print(stderr, file=sys.stderr)


if __name__ == "__main__": main()
