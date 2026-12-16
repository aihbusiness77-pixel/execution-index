"""The collection workflow must have everything the collector reads.

The collection job checks out the repository sparsely, because the archive
is large and the job only adds to it. A sparse checkout that leaves out
a file the collector reads does not fail loudly: the file is simply absent,
and whatever depends on it quietly degrades. That happened once: the
profiles of the trader's output bound were not in the checkout, so the
bounds that the empirical profiles locate were decoded at load time but
not stored with the records, and the stored fields and the decoded fields
disagreed.

The check is here so that it cannot happen again silently.

The workflow also carries the backstop that restarts the chain when it
breaks. The backstop used to start a run of its own every half hour, and
every one of those runs dispatched a successor, so the chain forked: four
runs started at every ten minute boundary, one of them collected the
window and the other three were cancelled by the concurrency group. The
backstop now reads the heartbeat of the chain first and does nothing when
the chain is alive. The checks here are about that, because the shape of
the chain is the thing that is easy to break by accident and hard to see.
"""

from __future__ import annotations

import json
import os
import re
import unittest
from urllib.parse import urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "collect.yml")
PAGES = os.path.join(ROOT, ".github", "workflows", "pages.yml")

# Every file under data/ that the collector reads while it runs.
REQUIRED = (
    "/data/pools.json",
    "/data/venues.json",
    "/data/prices.json",
    "/data/collector_state.json",
    "/data/calldata_profiles.json",
)


def workflow_text() -> str:
    with open(WORKFLOW, "r", encoding="utf-8") as handle:
        return handle.read()


def job_bodies(text: str) -> dict[str, str]:
    """The body of every job, keyed by the job's name.

    The workflow is read as text rather than parsed, because the project
    has no third party dependencies and a YAML parser is one. The jobs
    are the only keys that sit at two spaces of indentation, which is
    enough to find them.
    """
    jobs: dict[str, list[str]] = {}
    current: str | None = None
    for line in text.splitlines():
        match = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if match:
            current = match.group(1)
            jobs[current] = []
            continue
        if current is not None:
            jobs[current].append(line)
    return {name: "\n".join(lines) for name, lines in jobs.items()}


def sparse_checkout_patterns(job: str = "collect") -> list[str]:
    """The sparse checkout of one job."""
    bodies = job_bodies(workflow_text())
    body = bodies.get(job, "")
    match = re.search(
        r"sparse-checkout:\s*\|\n(?P<body>(?:\s{12}.*\n)+)", body
    )
    if match is None:
        return []
    return [
        line.strip()
        for line in match.group("body").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


class TestCollectionCheckout(unittest.TestCase):
    def test_the_workflow_has_a_sparse_checkout(self) -> None:
        self.assertTrue(
            sparse_checkout_patterns(),
            "the collection workflow does not declare a sparse checkout",
        )

    def test_every_file_the_collector_reads_is_in_the_checkout(self) -> None:
        patterns = sparse_checkout_patterns()
        for path in REQUIRED:
            with self.subTest(path=path):
                self.assertIn(
                    path,
                    patterns,
                    f"{path} is not in the sparse checkout of the collection "
                    "workflow, so the collector would run without it",
                )

    def test_the_checkout_does_not_pull_the_whole_archive(self) -> None:
        # The archive is the largest thing in the repository. The job adds
        # a window to it and never reads it, so the checkout must not
        # carry it.
        patterns = sparse_checkout_patterns()
        self.assertNotIn("/data/archive/", patterns)
        self.assertIn("/data/archive/index.json", patterns)

    def test_the_backstop_reads_the_heartbeat(self) -> None:
        # The backstop needs the state file, because the time of the last
        # collection is the heartbeat of the chain, and it needs the script
        # that reads it.
        patterns = sparse_checkout_patterns("heartbeat")
        self.assertIn("/data/collector_state.json", patterns)
        self.assertIn("/scripts/", patterns)
        self.assertIn("chain_heartbeat.py", workflow_text())


class TestTheChain(unittest.TestCase):
    """The chain must stay a chain."""

    def test_a_dispatch_always_collects(self) -> None:
        body = job_bodies(workflow_text()).get("collect", "")
        self.assertIn("github.event_name == 'workflow_dispatch'", body)

    def test_a_scheduled_run_collects_only_when_the_chain_is_broken(self) -> None:
        body = job_bodies(workflow_text()).get("collect", "")
        self.assertIn("needs.heartbeat.outputs.alive != 'true'", body)

    def test_a_scheduled_run_dispatches_nothing_while_the_chain_is_alive(self) -> None:
        # This is the check that stops the fork. A scheduled run that
        # finds the chain alive must not dispatch a successor, because
        # the successor would dispatch another one, and the chain would
        # double every half hour.
        body = job_bodies(workflow_text()).get("dispatch", "")
        self.assertIn("needs.heartbeat.outputs.alive != 'true'", body)

    def test_a_cancelled_collection_dispatches_nothing(self) -> None:
        # A collection is cancelled when another link of the chain is
        # collecting at the same time. That link dispatches its own
        # successor, so dispatching here as well forks the chain.
        body = job_bodies(workflow_text()).get("dispatch", "")
        self.assertIn("needs.collect.result != 'cancelled'", body)

    def test_the_backstop_fires_more_than_twice_an_hour(self) -> None:
        # The backstop is the only thing that restarts a broken chain,
        # and a broken chain is a hole in the series. It fires every ten
        # minutes, and it does nothing at all while the chain is alive.
        text = workflow_text()
        match = re.search(r'cron:\s*"([^"]+)"', text)
        self.assertIsNotNone(match)
        minutes = [part for part in match.group(1).split()[0].split(",") if part.isdigit()]
        self.assertGreaterEqual(
            len(minutes),
            6,
            "the backstop fires less often than every ten minutes",
        )

    def test_the_heartbeat_threshold_is_short(self) -> None:
        # GitHub delays scheduled workflows, and the delay was measured
        # at up to twenty minutes. A long threshold means the chain is
        # down for the sum of the two. The threshold can be short now,
        # because a backstop that starts a second link by mistake is
        # harmless: the claim lets only one link dispatch.
        body = job_bodies(workflow_text()).get("heartbeat", "")
        match = re.search(r"--max-age-minutes (\d+)", body)
        self.assertIsNotNone(match)
        self.assertLessEqual(
            int(match.group(1)),
            15,
            "the heartbeat threshold is longer than the schedule's delay",
        )

    def test_the_backstop_is_a_schedule_and_not_a_dispatch(self) -> None:
        text = workflow_text()
        self.assertIn("cron:", text)
        body = job_bodies(text).get("heartbeat", "")
        self.assertIn("github.event_name == 'schedule'", body)

    def test_the_dispatch_is_claimed_before_it_is_made(self) -> None:
        # Exactly one link of the chain may dispatch the next run. The
        # claim is a push, so of two links that read the same counter
        # exactly one push is accepted.
        body = job_bodies(workflow_text()).get("dispatch", "")
        self.assertIn("claim_dispatch.py", body)
        self.assertIn("steps.claim.outputs.claimed == 'true'", body)
        self.assertLess(
            body.index("claim_dispatch.py"),
            body.index("actions/workflows/collect.yml/dispatches"),
            "the dispatch happens before the claim",
        )


class TestThePublishedPage(unittest.TestCase):
    """The Check page has to be openable by a judge, not only locally."""

    URL = "https://aihbusiness77-pixel.github.io/execution-index/"

    def pages_text(self) -> str:
        with open(PAGES, "r", encoding="utf-8") as handle:
            return handle.read()

    def test_the_workflow_publishes_the_app_directory(self) -> None:
        text = self.pages_text()
        self.assertIn("actions/deploy-pages", text)
        self.assertIn("path: app", text)

    def test_the_workflow_checks_the_page_before_it_publishes_it(self) -> None:
        # A page that has drifted away from the data is worse than no
        # page, because it is a published claim.
        self.assertIn("sync_app.py --check", self.pages_text())

    def test_every_document_that_names_the_tool_names_its_address(self) -> None:
        for name in ("README.md", "DECK.md", "paper/index.md", "app/README.md"):
            with self.subTest(name=name):
                path = os.path.join(ROOT, *name.split("/"))
                with open(path, "r", encoding="utf-8") as handle:
                    text = handle.read()
                self.assertIn(
                    self.URL,
                    text,
                    f"{name} does not name the published address of the tool",
                )

    def test_the_page_makes_no_request_at_runtime(self) -> None:
        # The page is published as it is, with no build step, so a
        # request at runtime would be a request to a third party. The
        # page loads nothing from outside itself: every resource it
        # needs is a file in the same directory, and there is no fetch,
        # no analytics and no font from a CDN.
        with open(os.path.join(ROOT, "app", "index.html"), "r", encoding="utf-8") as handle:
            html = handle.read()
        for tag in ("script", "img", "iframe", "source", "video", "audio"):
            for match in re.findall(rf"<{tag}\b[^>]*>", html):
                for url in re.findall(r'(?:src|href)="([^"]+)"', match):
                    self.assertFalse(
                        url.startswith("http://") or url.startswith("https://"),
                        f"the page loads a third party resource: {url}",
                    )
        for match in re.findall(r"<link\b[^>]*>", html):
            for url in re.findall(r'(?:src|href)="([^"]+)"', match):
                self.assertFalse(
                    url.startswith("http://") or url.startswith("https://"),
                    f"the page loads a third party resource: {url}",
                )
        self.assertNotIn("fetch(", html)
        self.assertNotIn("XMLHttpRequest", html)

    def test_the_page_links_only_to_the_repository_and_to_the_explorers(self) -> None:
        # A link is a navigation and not a request, so the page may
        # point at the explorer of a deployment it publishes: the
        # addresses on the page have to be checkable by the reader, and
        # an address nobody can open is not evidence. Nothing else may
        # point outside the repository, and the only allowed hosts are
        # the ones in the deployment record itself, so the exception
        # cannot widen without the test noticing.
        with open(os.path.join(ROOT, "app", "index.html"), "r", encoding="utf-8") as handle:
            html = handle.read()
        with open(
            os.path.join(ROOT, "data", "deployments.json"), "r", encoding="utf-8"
        ) as handle:
            deployments = json.load(handle)
        allowed = {"github.com"}
        for record in deployments.values():
            allowed.add(urlparse(record["explorer"]).netloc)
        for marker in ("http://", "https://"):
            for line in html.splitlines():
                if marker in line and "href" in line:
                    for url in re.findall(r'href="([^"]+)"', line):
                        host = urlparse(url).netloc
                        self.assertIn(
                            host,
                            allowed,
                            "the page links to something outside the repository and the deployments",
                        )


if __name__ == "__main__":
    unittest.main()
