#!/usr/bin/env python3
"""Optional real-entry-point UI smoke test using existing Playwright/Chromium."""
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
    with tempfile.TemporaryDirectory() as directory:
        process = subprocess.Popen([sys.executable, "-m", "leonida_garage", "--data-dir", directory, "serve", "--port", "0"],
                                   cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            lines = [process.stdout.readline() for _ in range(4)]
            match = re.search(r"Open: (http://127\.0\.0\.1:\d+/)#token=(\S+)", "".join(lines))
            if not match:
                raise RuntimeError("No startup URL received")
            base, token = match.groups()
            url = base + "#token=" + token
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(executable_path=os.environ.get("GARAGE_CHROMIUM", "/usr/bin/chromium"),
                    headless=True, args=["--no-sandbox", "--disable-background-networking", "--disable-component-update", "--disable-sync", "--no-first-run"])
                context = browser.new_context(accept_downloads=True, viewport={"width": 1440, "height": 1000})
                outbound, errors = [], []
                def route(request_route):
                    if request_route.request.url.startswith(base):
                        request_route.continue_()
                    else:
                        outbound.append(request_route.request.url)
                        request_route.abort()
                context.route("**/*", route)
                page = context.new_page()
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.goto(url)
                expect(page.locator("#status")).to_contain_text("integrity ok")
                page.get_by_label("Name", exact=True).fill("Café Roadster 🚙")
                page.get_by_label("Model or personal identifier").fill("Original synthetic model")
                page.get_by_label("Collection state").select_option("owned")
                page.get_by_label("Plate (may repeat)").fill("OFFLINE1")
                page.get_by_label("Notes and sightings").fill("Original sighting\n日本語")
                page.get_by_label("Tags (comma separated)", exact=True).fill("rare, weekend")
                page.locator("#addCustomization").click()
                page.locator('#customization [data-role="key"]').fill("paint")
                page.locator('#customization [data-role="value"]').fill("green")
                page.locator("#addLoadout").click()
                page.locator('#loadouts [data-role="name"]').fill("Touring")
                page.locator('#loadouts [data-role="notes"]').fill("Personal definition")
                page.locator('#loadouts input[type="radio"]').check()
                page.locator("#loadouts").get_by_role("button", name="+ Setting", exact=True).click()
                page.locator('#loadouts [data-role="key"]').fill("equipment")
                page.locator('#loadouts [data-role="value"]').fill("touring preference")
                page.get_by_text("External identity references (advanced)", exact=True).click()
                page.locator("#addReference").click()
                for key, value in {"namespace": "example.synthetic", "profile": "demo", "save_slot": "slot-1", "key": "original-example-1"}.items():
                    page.locator('#references [data-role="' + key + '"]').fill(value)
                page.locator("#save").click()
                expect(page.locator("#message")).to_contain_text("Saved locally · revision 1")
                expect(page.locator("#vehicleList")).to_contain_text("Café Roadster 🚙")
                page.get_by_label("Notes and sightings").fill("A later edit")
                page.locator("#save").click()
                expect(page.locator("#message")).to_contain_text("revision 2")
                page.locator("#historySection > summary").click()
                page.locator("#history > details").last.locator("summary").click()
                page.locator("#history > details").last.get_by_role("button", name="Load this version into the form", exact=True).click()
                expect(page.get_by_label("Notes and sightings")).to_have_value("Original sighting\n日本語")
                page.locator("#save").click()
                expect(page.locator("#message")).to_contain_text("revision 3")
                with page.expect_download() as download:
                    page.locator("#export").click()
                export_path = Path(directory) / "download.json"
                download.value.save_as(export_path)
                exported = json.loads(export_path.read_text())
                assert len(exported["vehicles"]) == 1
                original = exported["vehicles"][0]
                assert original["data"]["active_loadout_id"] == original["data"]["loadouts"][0]["id"]
                page.reload()
                expect(page.locator("#status")).to_contain_text("1 vehicles")
                page.locator("#search").fill("no matching name")
                expect(page.locator("#vehicleList")).to_contain_text("No matching vehicles")
                page.locator("#search").fill("")
                page.locator("#newVehicle").click()
                page.get_by_label("Name", exact=True).fill("Different car, same plate")
                page.get_by_label("Plate (may repeat)").fill("OFFLINE1")
                page.locator("#save").click()
                expect(page.locator("#confirmDuplicate")).to_be_visible()
                page.locator("#confirmDuplicate").click()
                expect(page.locator("#status")).to_contain_text("2 vehicles")
                exported["vehicles"][0]["data"]["notes"] = "Reviewed imported note"
                page.locator("#importFile").set_input_files({"name": "incoming.json", "mimeType": "application/json", "buffer": json.dumps(exported).encode()})
                page.locator("#previewImport").click()
                expect(page.locator("#importPlan")).to_contain_text("conflict")
                expect(page.locator("#importPlan table")).to_contain_text("data.notes")
                page.locator("#importPlan select").select_option("use_incoming")
                page.locator("#applyImport").click()
                expect(page.locator("#message")).to_contain_text("Import committed: 0 added, 1 updated")
                expect(page.locator("#status")).to_contain_text("2 vehicles")
                page.locator("#vehicleList").get_by_role("button", name=re.compile("Café Roadster")).click()
                expect(page.get_by_label("Notes and sightings")).to_have_value("Reviewed imported note")
                other = context.new_page(); other.on("pageerror", lambda error: errors.append(str(error)))
                other.goto(url)
                other.locator("#vehicleList").get_by_role("button", name=re.compile("Café Roadster")).click()
                other.get_by_label("Notes and sightings").fill("Stale tab edit")
                page.get_by_label("Notes and sightings").fill("First tab wins")
                page.locator("#save").click(); expect(page.locator("#message")).to_contain_text("Saved locally")
                other.locator("#save").click(); expect(other.locator("#message")).to_contain_text("Vehicle changed")
                other.close()
                page.locator("#backup").click(); expect(page.locator("#message")).to_contain_text("Backup integrity verified")
                page.get_by_text("Adapter contract · synthetic preview only", exact=True).click()
                page.locator("#adapterExample").click(); page.locator("#adapterPreview").click()
                expect(page.locator("#adapterOutput")).to_contain_text('"status": "matched"')
                expect(page.locator("#adapterOutput")).to_contain_text('"native_verified": false')
                page.set_viewport_size({"width": 390, "height": 844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "Mobile layout overflow"
                assert not outbound, f"Unexpected remote page requests: {outbound}"
                assert not errors, f"Browser errors: {errors}"
                print("PASS: real CLI + Chromium UI create/edit/loadouts/history/export/import/duplicate review/two tabs/backup/synthetic preview/mobile layout; no remote page requests or JS errors")
                print("Chromium: " + browser.version)
                context.close(); browser.close()
        finally:
            process.terminate()
            _, stderr = process.communicate(timeout=10)
            if stderr:
                print(stderr, file=sys.stderr)


if __name__ == "__main__":
    main()
