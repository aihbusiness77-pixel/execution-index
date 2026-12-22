# Handoff

Everything that a person must do, in the order that unblocks the most
work. Nothing in this list is a judgement call about the measurement: the
method, the numbers and the artifacts are done and committed. These are
accounts, a wallet and a voice.

The project is on the `main` branch of `aihbusiness77-pixel/execution-index`,
with the pre-registration tagged at `3f2c4ec`. The public repository is
`github.com/aihbusiness77-pixel/execution-index`. The history is pushed;
the working tree is the source of the next commit, and the exact head is
always `git log -1` rather than a number copied into this file, because a
copied number goes stale the moment the collector commits a window.

## What is done, and what is not

| Item | State | What it needs |
|---|---|---|
| The measurement, the method, the pre-registration | Done and committed | Nothing |
| The collector, the archive, the daily snapshots | Running in the public repository | Nothing |
| The published snapshot, the row table, the release asset | Published and checked | Nothing |
| The publication of the whole series | Published as `2026-12-15T095811Z`, 43 windows, 439,124 blocks, 174,030 swaps, its own release and an immutable row table | Nothing |
| The paper, the deck, the figures, the `Check` page | Written, and every number in them is checked by the test suite | Nothing |
| The USDG benchmark and the measured size curves the page estimates from | Measured over the committed archive, pinned to the published windows, published in the README, the paper, the page and a slide of the deck, and checked by two read-only scripts | Nothing |
| The independent reimplementation request | Written down as a task with the input, the expected output and every precision rule | A diff from somebody else (H7) |
| The contract, the signer, the deployment | Deployed on both testnets on 2026-12-16, read back and checked against the published numbers, with the addresses in the README and in `data/deployments.json` | Nothing |
| The Buildathon registration | Done on December 16, 2026 | Nothing |
| The buildathon project entry | Created and public on December 16, 2026, with the name, the description, the progress note, the tech stack, the category and the GitHub link | The demo video upload (H5) |
| The five official questions | Sent on December 22, 2026 to `openhouse@arbitrum.foundation` (the Discord account is suspended, so the email was used) | An answer from the organisers |
| The Flashbots collaboration issue | Opened on 2026-12-16 as issue 208 in `flashbots/mev-research`, with the text as posted committed in `docs/FLASHOBOTS-ISSUE.md` | Nothing (H6) |
| The demo video | Rendered on December 18, 2026: `media/execution-index-demo.mp4`, narrated and captioned | A person to upload it to the project entry (H5) |
| The wallet key | In `.secrets/wallet.json` on one machine, ignored by git, not backed up anywhere | A person: a copy on paper or on a second offline medium |

Three things need a person today, and all are small: ask the five questions
in the Arbitrum Discord (H3), upload the rendered demo video to the project
entry (H5), and write the wallet key on paper. The registration (H2) was
completed on December 16, 2026, the project entry is public, and the
deployment (H4) is done, so what a judge can see on the day
no longer depends on a faucet.

The wallet key is the one item with no deadline attached to it that still
matters. The prize is paid in instalments over months, and the key that
receives it exists in exactly one file on exactly one machine. If that
machine is lost before March, the prize cannot be moved. Writing the twelve
words on paper takes five minutes and removes the risk.

The order that unblocks the most work is H3 first, then H5. The questions
are worth asking before the build window opens, because the answer to O4
decides whether the in-person phase is in scope at all.

## H1. Create the GitHub repository and push (blocking, about twenty minutes)

**Done on 2026-12-15.** The repository exists, it is public, and the whole
history is pushed to `main`. The owner placeholder has been replaced with
`aihbusiness77-pixel` in `README.md`, `paper/index.md` and `CITATION.cff`.

The commands below are the ones that were used, kept for the record.

This is the single item that blocks the rest. The collector, the
continuous series and the daily snapshots all run as GitHub Actions in
that repository. Until it exists, the project cannot collect on a
schedule.

```bash
cd C:\Users\artin\Desktop\execution-index
gh repo create execution-index --public --source=. --remote=origin --push
```

If the `gh` command is not available, create the repository at
github.com/new, leave it empty, and then:

```bash
cd C:\Users\artin\Desktop\execution-index
git remote add origin https://github.com/<your-user>/execution-index.git
git push -u origin main
```

The repository must be **public**. GitHub Actions minutes are free for
public repositories and the project has no budget for private minutes.

Then replace the placeholder owner in three files. Search for `OWNER` and
replace it with the account name:

| File | Occurrences |
|---|---|
| `README.md` | the clone command in section 8 |
| `paper/index.md` | the clone command in section 7 |
| `CITATION.cff` | the repository, the URL and the three reference URLs |

```bash
# from the repository root, after the repository exists
python - <<'PY'
import pathlib
owner = "<your-user>"
for name in ("README.md", "paper/index.md", "CITATION.cff"):
    path = pathlib.Path(name)
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("OWNER", owner), encoding="utf-8")
    print("updated", name)
PY
git add -A
git commit -m "docs: point the links at the published repository"
git push
```

After the push, the scheduled collector starts on its own. Verify it on
the repository's Actions tab within twenty minutes, and check that
`data/archive/` has gained a window.

## H2. Register for the Buildathon

**Done on December 16, 2026.** The registration was completed as an
individual, and the dashboard shows the entry as registered:
<https://arbitrum-saopaulo.hackquest.io/dashboard>. The registration
closes on March 1, 2027 at 04:59, and the build window runs from February
8 to February 28, 2027.

Solo participation is explicitly allowed and existing projects are
allowed, which matters because the measurement already exists before the
window opens. The official page says it in words: "Yes. Existing projects
are welcome, and teams with a working product or prototype are especially
encouraged to apply."

The registration is a HackQuest account and it needs a person:

```
https://arbitrum-saopaulo.hackquest.io/?redirect=%2Fbuildathon%2F39c0c303-d485-4d36-ada0-356b988f0618%2Fregister
```

"Continue with Google" is the shortest path, and the email and password
form is the alternative. The page was read on December 15, 2026 and the
sign-in dialog is the first thing it shows.

**What the registration asked for, and what was entered.** The "About You"
form asks for the name, the location, a description of the idea, the
website of the project, and an Arbitrum One wallet address. The wallet
address entered is the project's publisher address,
`0xF625594382309B423921A5ED11031d1968069A3a`, whose key is in
`.secrets/wallet.json` on the founder's machine. It is a valid address on
Arbitrum One and it can receive the USDG the prize is paid in, but it
holds no ETH and has never sent a transaction on Arbitrum One, so it has
to be funded with a little ETH before a prize can be moved out of it. See
`docs/planning/FINDINGS.md` F27.

**What the dashboard still shows.** The project entry itself is created
from the dashboard with a single field, the project name. The name to
enter is `Execution Index`. The buildathon page also lists a community
channel to join and the workshop schedule, and the submission itself is
made from the dashboard during the build window.

**The project entry, created on December 16, 2026.** The entry is created
and public at `https://arbitrum-saopaulo.hackquest.io/projects/Execution-Index`.
It carries the project name, the one line intro, the full description, the
progress note, the tech stack (Python, Solidity, Web3), the DeFi category,
the team leader and the GitHub link. The project page showed the entry as
"Below Entry Standard" while the demo video was missing; the video is now
rendered (H5) and only the upload is left.

Three things on that form still need a person, and only one of them is
needed before the window opens:

| Field | State | What it needs |
|---|---|---|
| The demo video | Rendered, `media/execution-index-demo.mp4` | The upload, H5 |
| The wallet | Not connected | A wallet connection in the founder's own browser. The wallet address is already in the registration form and the page does not need it to be connected twice, so this is a low priority |
| The pitch video | Empty | Optional, and not required by the entry standard |

The official page is `https://openhouse.arbitrum.io/`, and the contact
address for the questions of H3 is `openhouse@arbitrum.foundation`.

## H3. Ask the official questions

Five questions in `DECISIONS.md` (O1 to O4 and O6) are unanswered and each
one changes the submission strategy. They are listed in the Arbitrum Open
House channels and at the workshops.

The text to send is written down and ready to copy, in
`docs/planning/OFFICIAL-QUESTIONS.md`: a full email to
`openhouse@arbitrum.foundation` and a five line version for the
Discord.

| ID | Question | Why it matters |
|---|---|---|
| O1 | May a project enter more than one category, and does that affect the ranking? | Decides whether the Promising Products track is a second shot or a distraction. |
| O2 | Does one submission win one prize, or can it win several? | Decides whether to submit one entry or several. |
| O3 | Does the prize reserved for Robinhood Chain accept a Robinhood Chain testnet deployment, or does it need mainnet? | Decides whether the existing deployment is enough for one of the three prizes. |
| O4 | Are travel costs covered for the Founder House award? | The Founder House is worth $235K and the founder cannot travel. If travel is covered, the calculus changes completely. |
| O6 | Does the deployment requirement mean the product's user-facing entry point, or is a published contract enough? | Decides how much of the remaining time goes to the front end. |

O4 is the highest value question in the list. Ask it first.

The general deployment requirement is not a question any more. The published
judging criteria say: "Your project must be deployed on an Arbitrum chain to
qualify. For example: Arbitrum Sepolia, Arbitrum One, Robinhood Chain, or
others." The two testnet deployments qualify under it.

Ask them in the Arbitrum Discord, where the organisers are active, and
record the answers with the date in `docs/planning/DECISIONS.md`.

The invite is <https://discord.gg/Arbitrum>, and the channel the
buildathon page links is `#open-house`. The Telegram group the buildathon
card lists is <https://t.me/+ZN77vVNrlUEwNjNi>, and joining it closes the
first item of the buildathon's own to-do list; it opens in the Telegram
app rather than in a browser, so it needs the founder's phone or desktop.

## H4. Fund the testnet wallet, then the deployment is one command

**Done on 2026-12-16.** Both networks are funded and both deployments are
live at the same address, because the contract address is derived from the
publisher and the nonce and both are the same on the two chains:

| Network | Contract | Explorer |
|---|---|---|
| Arbitrum Sepolia | `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` | https://sepolia.arbiscan.io/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D |
| Robinhood Chain testnet | `0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D` | https://explorer.testnet.chain.robinhood.com/address/0xcC38F304c32c3A701E24Cb7adC76A4BD0fbdeB1D |

Each carries the publication `2026-12-15T095811Z`, the snapshot digest
`be4bac6588c524304b208781ee2715d9f24786326e716e88b9267c85dcd6a01b`, 39
pools and 174,030 swaps, and each was read back from the chain after it
was written: the headline and 113 pool buckets were compared with the
published ones and they agree. The records are in `data/deployments.json`
and in the README.

The project custodies nothing. The wallet holds testnet funds and nothing
else, and it signs the two testnet publications and nothing else.

**The wallet exists.** It was created on 2026-12-15 with
`python scripts/create_wallet.py`, and its key is in `.secrets/wallet.json`,
which git ignores. The public address is:

```
0xF625594382309B423921A5ED11031d1968069A3a
```

The key holds nothing but testnet funds, and it never leaves the machine.
Back the file up somewhere safe before the buildathon, and do not commit
it.

**The funding, for the record.** The faucet claims were made in a browser
on 2026-12-16. Two keys were pasted into the chat while checking which
wallet the funds had reached; both belong to empty testnet wallets, so
nothing was exposed, and neither was used. If a key ever reaches a chat,
a ticket or a pull request, the rule is: burn it, make a new one, fund
it and deploy again. `scripts/set_wallet.py` puts a key into the ignored
file from the clipboard or from standard input, and prints the address the
key derives to, so the key never has to be typed into a command that
records it.

The deployment is one command per network:

```bash
python scripts/deploy.py --network arbitrum-sepolia
python scripts/deploy.py --network robinhood-testnet
```

The script deploys the contract, writes the publication, writes the pool
table in batches, reads the contract back, compares it with the published
numbers and records the result in `data/deployments.json`. If the contract
does not carry the published numbers, the script fails and nothing is
recorded.

A second deployment on a network that already has one is refused unless
`--force` is passed, because it would leave the old contract on chain
carrying the first publication and put a second address in the record.
The check is the only thing that stands between a re-run and a second
contract, so it is deliberate. To read a deployment back without sending
anything:

```bash
python scripts/deploy.py --network arbitrum-sepolia --verify-only
python scripts/deploy.py --network robinhood-testnet --verify-only
```

The gas on both testnets is free, and the base fee is a fraction of a
cent. The cost was the wall-clock time of the two faucet claims.

If a wallet is needed for a submission form, use a burner.

Record the public address, never the key, in the README when the
deployments go live. Done.

**The balance can be checked without a faucet page.** The faucet on the
Arbitrum Sepolia host did not resolve from the build machine, and the
Robinhood faucet refused an automated request with a rate limit, so the
claim has to be made in a browser. The balance can be read from the
command line, and this is the check that says whether the claim landed:

```bash
python scripts/check_balance.py
```

It prints the balance of the wallet on both networks. It was last run on
2026-12-16, after the claims: 0.035002 ETH on Arbitrum Sepolia and
0.009880 ETH on the Robinhood Chain testnet, both after the deployments
were paid for.

If the official Arbitrum Sepolia faucet refuses the claim, the claim can
be made on a mirror such as `https://www.alchemy.com/faucets/arbitrum-sepolia`
or `https://sepoliafaucet.com`, which ask for a GitHub login and ask for
nothing else. Any source of testnet ETH is acceptable: the deployment
costs a fraction of a cent and the contract is the same contract.

## H5. Upload the demo video (rendered on December 18, 2026)

**The video is rendered.** It is `media/execution-index-demo.mp4`, two
minutes and nine seconds, 1080p, with a spoken narration and burned in
captions, and the cover image for the form is
`media/execution-index-demo-cover.png`. It is produced by
`scripts/make_demo_video.py` from the published artifacts, so every
number it shows and every number it speaks is read from the publication
rather than typed in, and the narration text is written out in
`media/demo/narration.txt` for review.

What a person still has to do is upload it: the HackQuest project entry's
demo video field takes the file, and that is a form submission on a
signed in account.

The longer script in `README.md` section 12 is the source for a spoken
pitch, and it stays useful if the video is ever re-recorded by hand. The
three questions it invites are worth having answers ready for:

1. How do you know the fee is right?
2. How do you know the reference price is right?
3. Why is 98.6 percent of swaps having no recoverable trader's bound not
   a decoder failure?

The answers are in `METHODOLOGY.md` sections 4.1 to 4.3.

## H6. The Flashbots collaboration path (closed on December 16, 2026)

**The grant programme is paused.** The Flashbots research repository says on
its front page: "grant giving through FRP is currently paused, but we remain
open to collaboration through the program." The proposal template says the
same: "FRP is currently paused, so new submissions will not be processed."

Earlier drafts of this file carried a deadline of February 7, 2027 and a
$15,000 payout. Both were wrong, and both were corrected on December 15,
2026 against the source. There is no deadline to miss, because
applications are rolling, and there is no grant to apply for, because the
programme is paused.

**What was still open** was the collaboration path, and it was cheap: an
issue in `github.com/flashbots/mev-research` that points at the public
measurement and asks whether it is useful for the Arbitrum arm of FRP-56.
The process document says that "Opening or answering issues in this
repository are ways to signal interest and demonstrate qualification as a
contributor." One issue, one GitHub account, no form.

**What happened.** The issue was opened on December 16, 2026:
<https://github.com/flashbots/mev-research/issues/208>. The text as posted
is committed in `docs/FLASHOBOTS-ISSUE.md`, so what was asked is part of the
project rather than a post that cannot be checked later. Nothing is
pending from a person: the artifact, the paper and the dataset are already
public and are linked from the issue.

**What remains.** A reply from the team, and the answers to the four
sub-questions in the issue. Those are not owed by anyone and have no
deadline.

The same artifact is reused: the paper, the dataset and the code. The
proposal text, if the programme reopens, is in `docs/planning/FRP.md`,
which also carries the literature review status and the two questions that
were still open:

- Does the Fellowship require a mainnet deployment? `DECISIONS.md` O5.
- Is a measurement artifact eligible, or is it expected to be a product?

## H7. The independent reimplementation (the best contribution available)

`METHODOLOGY.md` section 5.5 and `CONTRIBUTING.md` both list this as open,
and it is the highest value contribution the project can receive. A second
implementation of M1, in another language or by another person, on one
pool over one day, with the outputs diffed.

The golden fixtures in `data/fixtures/swaps_arbitrum_one.json` hold the
raw log, the raw transaction and the expected decoded values for forty
real swaps, so a second implementation can be diffed without re-deriving
the fixture format.

What has changed since this item was written: the repository now contains a
second implementation written by the same author, in
`validation/independent_m1.py`. It shares no code with the production
package, it re-reads the window from the chain, and it agrees with the
published summary on every statistic and every row. It found two real
arithmetic defects: the truncation of the shortfall, and the counting of
the threshold shares on the rounded published values instead of on the
exact ones. Both have been fixed and recorded in `METHODOLOGY.md`
section 7.

That work does not close this item. An implementation by the same author
cannot catch a misconception that the author holds twice, because both
implementations would be wrong in the same direction and the diff would be
clean. An external one can, and it remains the highest value contribution
available.

**What changed on December 15, 2026: the request became a task.** It used
to be a paragraph that an outsider would have had to turn into a task
themselves, which in practice means it would not have been done. Now:

| Part | Where |
|---|---|
| The specification, with every rule that changes a number | `docs/REPRODUCE-M1.md` |
| The input: chain data only, 2,740 rows for one pool over one block range | `data/repro/m1_task_usdc_weth.csv` |
| The expected per-swap output | `data/repro/m1_expected_usdc_weth.csv` |
| The expected summary | `data/repro/m1_expected_usdc_weth.json` |
| The check that the package is self-consistent | `python scripts/make_repro_task.py --verify` |
| A third implementation, written differently, against every row | `tests/test_repro_task.py` |

The expected values are the values the production pipeline produces for
the same pool over the same range, so a disagreement is a disagreement
about the production pipeline.

**What this item still needs from a person.** Nothing is required, and
that is the point of the change: the task can be handed to anybody with
a repository and an afternoon. The only thing a person can add is the
diff itself. The places worth posting it, in the order the project
prefers them:

1. The issue tracker of this repository, as an issue titled
   "Independent M1 reimplementation: [your language]".
2. The pull request route, which adds the implementation and the diff.
3. The Flashbots research repository, if the answer to the question about
   the measurement is wanted there too.

Do not write the specification again when posting it. Link to
`docs/REPRODUCE-M1.md` and let the file be the specification, so that
there is one version of it rather than two.

## What is already done, for reference

| Item | State |
|---|---|
| The pool universe, frozen with its selection rule | `data/pools.json` |
| The collector, with per-block on-chain fees and stored calldata | `execution_index/collector.py` |
| The five metrics | `execution_index/metrics.py` |
| The pre-registration, tagged | `METHODOLOGY.md`, tag `pre-registration` |
| The first published snapshot | `snapshots/published/2026-12-14.md` |
| The current publication, over the whole series | `snapshots/published/2026-12-15T095811Z.md` |
| The daily series snapshots | `snapshots/<date>.md` |
| The paper | `paper/index.md`, with three generated figures in `paper/figures/` |
| The `Check` page | `app/` |
| The on-chain publication: the contract, the signer, the deployment | `contracts/ExecutionIndex.sol`, `execution_index/tx.py`, `execution_index/abi.py`, `scripts/deploy.py`, and the addresses in `data/deployments.json` |
| The check that a deployment still carries the published numbers | `python scripts/deploy.py --network <network> --verify-only`, which sends nothing |
| The reference price sensitivity, the dated analysis of the construction | `scripts/reference_sensitivity.py`, `data/derived/reference_sensitivity.json`, `tests/test_reference_sensitivity.py` |
| The submission deck | `DECK.md` |
| The offline test suite | `tests/` |
| A second implementation of M1, used as a cross check | `validation/independent_m1.py` |
| The full-archive audit that re-derives every published number | `validation/independent_audit.py`, the eighth step of `scripts/reproduce.sh` |
| The dataset layer: the archive is the database, the gaps are published | `execution_index/dataset.py` |
| The scheduled collection workflow | `.github/workflows/collect.yml` |
| The daily snapshot workflow | `.github/workflows/snapshot.yml` |
| The continuous integration workflow | `.github/workflows/ci.yml` |
