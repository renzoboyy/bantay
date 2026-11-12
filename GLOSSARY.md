# Glossary

Written in my own words, checked against sources on 2026-11-12.

## InstaPay

From my experience, InstaPay, alongside QR Ph, has become a payment standard in the Philippines, where, similar to how Apple Pay is available in mobile devices, has become a convenient way for Filipinos to do cashless transactions without needing a separate Debit/Credit Card. It's hassle free, and about the same efficiency and speed as global methods. It's widely used by digital banks and traditional banks, and is up 24/7. One convenient way that InstaPay is being utilized is the usage of QR Code payments, like QR Ph, where its transfers themselves are handled by InstaPay. Because of its nature, and because it's super convenient, there is always going to be a risk of fraud, since the money you transfer quickly can't always be quickly pulled back.

## PESONet

Unlike InstaPay, this is more of a batch-by-batch, non-instant transfer. Multiple money transfers are logged, and on specific days and times, will be completed. Because of this, it's become one of the most convenient ways to transfer amounts way bigger than InstaPay's 50,000, being a low-cost option, and its non-instant nature allows banks to verify transfers and possibly check for fraud.

## Idempotency

Idempotency serves as some sort of system that tells the users "Yeah, I know"; a request is stored in a key, and whenever the same request is handled a second time in the system, such as a retry due to poor connectivity, it will use that same key. If a new request has been created by the user manually (e.g. tried to send the exact amount of money to the same details two times on purpose), the second or next request will have its own key, with it being reused in cases of automatic retries.

## Double-entry

Transfers should always be logged as a deduction from the sender, and an addition to the receiver: if I give my friend 1,000php, I lose 1000php and my friend gets 1000php at the same time. If one or the other is not successfully managed, do NOT complete it at all. Applying the zero sum rule, if both sides do not equate to zero (-1000 + 1000 = 0), then it will NOT be completed as well.
