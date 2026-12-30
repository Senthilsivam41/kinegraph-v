"""Opt-in local browser check with synthetic API responses."""
import os
from pathlib import Path

import pytest


@pytest.mark.skipif(not os.getenv("RISK_TEST_CHROME"), reason="requires local Chrome")
def test_warning_display():
    from playwright.sync_api import sync_playwright, expect

    frontend = Path(__file__).resolve().parents[2] / "frontend"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ["RISK_TEST_CHROME"])
        page = browser.new_page()
        page.route("https://review.test/*", lambda route: route.fulfill(
            path=frontend / route.request.url.split("/")[-1]))
        review = dict(revision_id="revision", proposal_ref="proposal", impact="nonfinancial",
                      within_limits=True, status="pending", is_current=True, sequence=0,
                      context_refs=[], history=[], actions=["confirm"], incidents=[],
                      policy_version="v2", amendment_summary="Leave", impact_assessment="No payroll impact")
        case = dict(reason="Shared dependency", resolution="approved", policy_version="v1",
                    decision="prior", sequence=3, outcomes=[dict(state="disputed")])
        page.route("**/lifecycle", lambda route: route.fulfill(json=[review]))
        page.route("**/precedents/prior", lambda route: route.fulfill(json=dict(documents=[], history=[
            dict(sequence=1, action_kind="impact_confirmed", context_refs=["document-id"])])))
        for state, label in [("active", "Active warning"), ("advisory", "Advisory"),
                             ("unavailable", "Historical check unavailable"), ("no-match", "No matching")]:
            review["risk"] = dict(state=state, graph_lag=None, vector_lag=None if state == "advisory" else 10,
                                  threshold=300, cases=[case] if state in ("active", "advisory") else [])
            page.goto("https://review.test/leave-reviews.html")
            expect(page.locator(".risk")).to_contain_text(label)
            expect(page.locator("textarea")).to_have_count(int(state == "active"))
            if state == "active":
                page.get_by_text("Disputed incident", exact=False).click()
                expect(page.locator(".risk")).to_contain_text("document-id")
            if state == "advisory":
                expect(page.locator(".risk")).to_contain_text("Freshness unknown")
        stamp = "2026-01-01T10:00:00+00:00"
        review.update(sequence=1, actions=[], status="eligible", history=[
            dict(action_kind="impact_confirmed", recorded_time=stamp)])
        page.route("**/override-report", lambda route: route.fulfill(json=dict(
            overrides=1, decisions=3, override_rate=1/3, as_of=stamp)))
        page.route("**/revision/audit?*", lambda route: route.fulfill(json=dict(
            assessment=dict(impact="nonfinancial", context_refs=["original"], risk=dict(
                state="advisory", freshness="stale", graph_lag=301, vector_lag=10, threshold=300)),
            status="eligible", later_events=[])))
        page.reload()
        page.locator("#overrides summary").click()
        expect(page.locator("#overrides")).to_contain_text("33.3%")
        page.get_by_text("Policy evidence and review history").click()
        page.locator("select").select_option(stamp)
        expect(page.locator("[aria-live=polite]")).to_contain_text("stale · Graph 301s")
        browser.close()
