# Interface design

The choices behind the screens, for anyone changing them. The values live in [`web/app/globals.css`](../web/app/globals.css).

## The idea

A capiz window is the sliding window of old Filipino houses: a wooden frame with panes of translucent shell. Bantay uses it to answer the first question about any case: where is the money now?

The case page shows a window with three openings: sender, suspense, receiver. The amount sits in the opening that has the money. When a case is decided, the money moves and the shell pane slides over the side it cannot go to. This is the only large movement in the interface.

## Rules

- **The window is for transfers only.** The shell texture appears there and on the sign-in screen, never as decoration elsewhere.
- **Green is structure, terracotta is money going back.** Reject and "Returned" use terracotta. Nothing else does, errors included.
- **Say it in words.** Colour never carries a meaning alone.
- **Tables, not cards, for records.** Money is right-aligned in figures of equal width.
- **Reason before decision.** Why a transfer was held comes above the buttons at every width.
- **One typeface,** Hanken Grotesk, in a few sizes. Numbers that matter are large; labels stay small and quiet.

## The wallet

The front page is a customer's e-wallet with Bantay working inside it, because most people have used a wallet and few have seen a fraud queue.

- **Two brands.** Alon Wallet is bright blue, round and set in Plus Jakarta Sans. Bantay keeps its own green, corners and typeface. If they matched, nobody could tell which part is Bantay.
- **The wallet comes first.** The panel stays away until the first transfer. It slides in from the side, or up from below on a phone.
- **One short line for each step.** Opening it shows the real line of code and the test behind it. `web/lib/steps.test.ts` fails if either stops matching the source.
- **The replay is slow, the numbers are real.** The ledger takes milliseconds, so the panel plays its notes back at a readable speed and says so.
- **Yellow means look here:** a rule that fired, a hold, a side account.
- **It is always light.** A wallet app has its own look, so this page does not follow the system's dark mode.
- "Simulation" stays on screen the whole time, and nothing asks for a name, a number or a PIN.

The styles are in [`web/app/wallet.css`](../web/app/wallet.css).

## Colours

| Name | Light | Dark | Used for |
| --- | --- | --- | --- |
| `--ground` | `#edf2f0` | `#11201b` | Page |
| `--side` | `#e0e9e6` | `#0e1a16` | Queue column |
| `--opening` | `#ffffff` | `#1a2c26` | Openings, forms, the chosen case |
| `--sash` | `#12382f` | `#0b211b` | Menu |
| `--frame` | `#12382f` | `#3a6d5d` | Window frame |
| `--ink`, `--quiet` | `#13251f`, `#435951` | `#e6efeb`, `#a5bab2` | Text, secondary text |
| `--act` | `#12382f` | `#b9dccf` | Main button, the amount |
| `--return` | `#a83720` | `#f0967f` | Money going back |
| `--focus` | `#1b7a61` | `#7fd0b6` | Keyboard focus |

## Widths

| Width | Layout |
| --- | --- |
| Over 1200 px | Menu, queue, case with the decision beside the evidence |
| 960 to 1200 px | The same, with the decision above the evidence |
| Under 960 px | Menu on top. The queue and the case are separate screens |
| Under 720 px | The window stands upright and the pane slides down. Tables drop their extra columns |

With "reduce motion" on, the money and the pane change place without sliding.
