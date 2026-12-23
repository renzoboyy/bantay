# User manual

For analysts and seniors who work the queue. To install and start Bantay, see the [README](../README.md#run-it).

## Sign in

Open http://localhost:3000/cases and paste your analyst token. The demo tokens are in the README. You stay signed in until you close the tab or press **Sign out**.

| | Analyst | Senior |
| --- | --- | --- |
| Decide an open case | Yes | Yes |
| Decide an escalated case | No | Yes, unless they escalated it themselves |
| Search transfers and open accounts | Yes | Yes |
| See the Patterns page | No | Yes |

## Read the window

![A held case](img/case-page.jpg)

Every case shows a window with three openings: the sender, **Suspense** and the receiver. The amount sits where the money is now.

- **Held:** the money has left the sender and waits in Suspense. Neither side can use it.
- **Released:** the money has moved to the receiver.
- **Rejected:** the money has gone back to the sender.

## Work the queue

1. Open **Cases**. The total waiting is at the top, with the longest wait first in the list.
2. Choose a case. The lists **Open**, **Escalated**, **Released** and **Rejected** switch what is shown. **Order** can put the highest fraud score first instead.
3. Read **Why it was held**. Each line names a rule and the numbers that set it off.
4. Compare with the sender's **recent transfers**. A name opens that person's whole account.
5. Write a note, then choose an action.

| Action | What happens to the money | What happens to the case |
| --- | --- | --- |
| **Release** | Goes to the receiver | Closed for good |
| **Reject** | Goes back to the sender | Closed for good |
| **Escalate to a senior** | Stays in Suspense | Only a senior who did not escalate it can now release or reject it |
| **Keep on hold, add note** | Stays in Suspense | Unchanged, with your note in the log |

A closed case cannot be reopened. If a release turns out to be wrong, the correction is a new transfer.

The rest of the page is evidence:

- **Fraud score:** how much the transfer resembles fraud the model has seen, and why. It never holds or decides anything.
- **Summary:** the case in a few sentences.
- **Ledger entries:** every movement of this transfer's money. They always add up to zero.
- **Audit log:** who did what, when, and the note they wrote. Nobody can edit it.

## Rules that hold a transfer

| Rule | Holds a transfer when |
| --- | --- |
| Velocity | The sender already tried five transfers in the last 10 minutes |
| Near limit | It is ₱45,000 or more, within 10% of the ₱50,000 limit |
| Rolling sum | The sender's total reaches ₱100,000 within 10 minutes |
| New account | The sender's account is under 24 hours old and the amount is ₱10,000 or more |
| Rapid in-and-out | The sender received ₱5,000 or more in the last 10 minutes and is sending on at least 80% of it |

## Find a transfer

![Transfer search](img/transfers.jpg)

Open **Transfers**. Search by person, status, amount and date, in any combination. **First day** and **Last day** are both included. The search is kept in the page address, so a link to it opens the same results.

## Look up an account

Open **Accounts** and type part of a name or institution. An account page shows the balance, when it was opened, every case it was part of, and its transfers, newest first.

## Patterns (seniors)

Open **Patterns** to see what a single transfer cannot show:

- many people paying one account within an hour
- accounts that pass money straight on
- the money now held, by pair of institutions
- a watchlist of completed transfers with the highest scores. These are final, so the list is for review only.

## Send money

**Send money** stands in for a customer's banking app, so there is something to review. Choose a sender, a receiver and an amount up to ₱50,000. **Retry the same request** repeats the last request exactly, and shows that the money does not move twice.

## When something goes wrong

| Message | What to do |
| --- | --- |
| Sign in with a valid analyst token. | Check the token for missing characters. After a reset of the demo data, sign in again |
| Write a note first. It explains the decision in the audit log. | Every action needs a note |
| This case was already released (or rejected). | Someone else decided it first. Reload the page to see their note |
| Cannot reach the Bantay API. | Check that the containers are running: `docker compose ps` |

## Phone, keyboard and dark mode

On a phone, the queue and the case are separate screens, and **Back to the queue** returns to the list. Every control can be reached with Tab and pressed with Enter or Space. The colours follow the light or dark setting of your device.
