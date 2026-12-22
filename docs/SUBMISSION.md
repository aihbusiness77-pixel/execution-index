# Submission package

Everything a person needs to finish the entry, in the order it should be
done, with the text already written. Nothing here is sent by an agent: the
fields are filled in by the account holder.

The entry: <https://arbitrum-saopaulo.hackquest.io/projects/Execution-Index>

Deadlines: registration closed March 1, 2027 at 04:59; submissions open
February 8 and close at the same time; rewards are announced March 8 at
19:00. The internal target is February 25.

## What is left, and who does it

| Step | Who | Time | Why it is there |
|---|---|---|---|
| Upload the demo video | The account holder | 2 minutes | Clears "Below Entry Standard" |
| Send the five official questions | The account holder | 10 minutes | The answers can change the strategy |
| Write the wallet key on paper | The account holder | 10 minutes | The prize is paid in instalments to that wallet |
| Join the Telegram group | The account holder | 1 minute | Announcements and workshop links |
| Connect the wallet to the entry | The account holder | 1 minute | Optional, the address is already in the registration |
| External reimplementation | Anyone, an agent can prepare it | Hours | The only gap a second author closes |

## The HackQuest fields

Name: `Execution Index`

One line intro:

> A public, reproducible execution quality index for Arbitrum swaps: the
> gap between the quoted price and the realized fill, measured swap by
> swap, with the fee separated.

Description, first paragraph (the novelty is stated before the method):

> Execution quality on Arbitrum is mostly invisible: a trader sees the
> quoted price and the fee, and the difference between the quote and the
> fill is never published. Execution Index measures that difference for
> every swap in a pinned window, publishes the full distribution instead
> of a single number, and lets anyone re-derive every published figure
> from the committed raw data with one offline command.
>
> What is different about it, as properties rather than as a claim of
> priority: per-swap rows rather than an aggregate, the fee separated from
> the price impact on every row, the reference price taken from the chain
> itself (the previous swap in the same pool, which is exact for Uniswap V3
> style pools), the method and its thresholds pre-registered before the
> final numbers existed, swaps that cannot be attributed included rather
> than dropped, and a free offline reproduction with no API key and no
> paid service.

Then the measured headline: 174,030 swaps in 39 pools over 439,124 blocks
with no missing block, a median gross cost of 5.3804 basis points, of which
0.4634 is beyond the disclosed fee. Then the protection finding: a
recoverable slippage bound exists for 1.441 percent of swaps, the rest
routes through private executors that publish nothing, and of the readable
bounds 21.033 percent set no bound at all while none of the rest was
violated.

Tech stack: `Python`, `Solidity`, `Web3`

Category: `DeFi`

Links: the repository <https://github.com/aihbusiness77-pixel/execution-index>
and the live tool <https://aihbusiness77-pixel.github.io/execution-index/>.

## The three questions a judge can ask

1. How do you know the fee is right? The fee is read on chain from each pool
   at collection time, stored in parts per million, and the excess is the
   gross shortfall minus it. The fee treatment is pre-registered and the
   pools with a variable fee are published as such.
2. How do you know the reference price is right? The reference is the price
   the previous swap in the same pool left behind, which is exact for
   Uniswap V3 style pools because the price only moves inside a swap. The
   sensitivity to a different reference is measured and published: against
   a minute-level oracle the median gap moves from 5.4100 to 8.5929 basis
   points, so the reference choice is worth more than the metric itself,
   and that is why it is stated.
3. Why is 98.6 percent with no recoverable bound not a decoder failure? It
   is a statement about where the bound lives. Private executors and
   aggregators publish no interface, so the calldata carries no bound this
   project can locate. The decoder is measured against what it does find:
   1,645 recovered orders, 0 violated bounds among 1,255 validated ones,
   and an independent recount of the whole block.

## Wallet key backup

The key is in `.secrets/wallet.json` on one machine. Do this once:

1. Open the file and write the private key on paper, in two places at
   different physical locations, or one paper and one offline metal copy.
2. Never store it in a note, a screenshot, a chat message or a cloud drive.
3. The address is `0xF625594382309B423921A5ED11031d1968069A3a`. Recording the
   address somewhere is safe and useful; the key is not.
4. After writing it, read it back and compare every character against the
   file before closing the file.

One rule for any other address: a wallet whose key has ever been shared
anywhere, including a chat, is never funded again. The only wallet this
project uses is the deployment wallet above.

## Making the external reimplementation more likely

It is the highest value contribution and the hardest to get. What helps,
in order:

1. A five minute task rather than a day long one: the task in
   `docs/REPRODUCE-M1.md` is already scoped to one pool and one day, and
   `scripts/make_repro_task.py` generates the input and checks the answer.
2. Post where researchers read: the Flashbots issue is open
   (<https://github.com/flashbots/mev-research/issues/208>), the repository
   issue is open, and the Telegram group and the Arbitrum Discord reach
   the people at the event.
3. Say what the contributor gets: a named acknowledgement in the paper and
   in the README.
