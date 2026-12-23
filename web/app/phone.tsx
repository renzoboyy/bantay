"use client";

import { Plus_Jakarta_Sans } from "next/font/google";
import { useEffect, useRef, useState } from "react";
import { CaseStatus, effect, peso, Run, toCentavos, Wallet, WalletAccount, when } from "@/lib/api";
import Glyph from "./glyph";
import type { Attack } from "./panel";

// The wallet is another company's app, so it does not share Bantay's typeface.
const jakarta = Plus_Jakarta_Sans({ subsets: ["latin", "latin-ext"] });

export type Screen =
  | { name: "home" | "activity" | "inbox" | "message" | "pick" }
  | { name: "amount"; to: WalletAccount; preset?: number }
  | { name: "sending"; to: WalletAccount; amount: number; lost?: boolean }
  | { name: "receipt"; to: WalletAccount; amount: number }
  | { name: "burst"; to: WalletAccount };

const SCAM_CENTAVOS = 4_800_000;
const QUICK = [50_000, 500_000, 2_000_000, 4_500_000];
const TABS = [
  { name: "home", label: "Home" },
  { name: "activity", label: "Activity" },
  { name: "inbox", label: "Inbox" },
] as const;

const digits = (centavos: number) => (centavos / 100).toLocaleString("en-PH");
const whole = (centavos: number) => peso(centavos).replace(".00", "");
const Avatar = ({ name }: { name: string }) => (
  <span className="avatar" data-tint={name.charCodeAt(0) % 5} aria-hidden="true">
    {name[0]}
  </span>
);

type Props = {
  wallet: Wallet | null;
  screen: Screen;
  go: (screen: Screen) => void;
  send: (to: WalletAccount, amount: number) => void;
  burst: () => void;
  result: Run | null;
  status: CaseStatus | null;
  attack: Attack | null;
  leaveAttack: () => void;
  side: boolean;
  unread: boolean;
  busy: boolean;
  error: { text: string; offline: boolean } | null;
  retry: () => void;
  known: (transferId: number) => boolean;
  show: (transferId: number) => void;
};

export default function Phone(p: Props) {
  const { wallet, screen, go } = p;
  const title = useRef<HTMLHeadingElement>(null);
  const first = useRef(true);
  const tab = TABS.find((t) => t.name === screen.name || (t.name === "inbox" && screen.name === "message"));

  // The button that was pressed is gone with its screen, so focus goes to the new screen's heading.
  useEffect(() => {
    if (first.current) first.current = false;
    else title.current?.focus({ preventScroll: true });
  }, [screen.name]);

  const top = (text: string, back?: Screen) => (
    <div className="top">
      {back && (
        <button aria-label="Back" onClick={() => go(back)}>
          <Glyph name="back" />
        </button>
      )}
      <h1 ref={title} tabIndex={-1}>
        {text}
      </h1>
    </div>
  );

  return (
    <section className={`phone ${jakarta.className}`} aria-label="Alon Wallet">
      <div className="status" aria-hidden="true">
        <span>9:41</span>
        <span>{screen.name === "sending" && screen.lost ? "No signal" : p.attack === "signal" ? "Weak signal" : "5G"}</span>
      </div>
      {p.side && (
        <button className="side" onClick={p.leaveAttack} disabled={p.busy}>
          Side account for this attack. <u>Back to yours</u>
        </button>
      )}

      {!wallet ? (
        <div className="screen splash">
          <Wave />
          <h1 ref={title} tabIndex={-1}>
            Alon Wallet
          </h1>
          {p.error ? (
            <div role="alert">
              <p>{p.error.offline ? "The server is not answering." : p.error.text}</p>
              <button className="pay" onClick={p.retry}>
                Try again
              </button>
              {p.error.offline && <video src="/bantay.mp4" controls playsInline preload="none" aria-label="A 28-second silent film of Bantay holding a transfer" />}
            </div>
          ) : (
            <p className="slow">Waking the server. This can take a minute.</p>
          )}
        </div>
      ) : (
        <div className="screen" key={screen.name}>
          {screen.name === "home" && (
            <>
              {top(`Hi, ${wallet.account.holder_name.split(" ")[0]}`)}
              <div className="card">
                <Wave />
                <small>Balance</small>
                <strong className="amount">{peso(wallet.account.balance_centavos)}</strong>
                <button onClick={() => go(p.attack === "burst" ? { name: "burst", to: wallet.contacts[0] } : { name: "pick" })}>
                  <Glyph name="send" /> Send money
                </button>
              </div>
              <h2>Quick send</h2>
              <ul className="people">
                {friends(wallet).map((c) => (
                  <li key={c.id}>
                    <button onClick={() => go({ name: "amount", to: c })}>
                      <Avatar name={c.holder_name} />
                      {c.holder_name.split(" ")[0]}
                    </button>
                  </li>
                ))}
              </ul>
              <h2>Latest</h2>
              <History {...p} wallet={wallet} limit={3} />
            </>
          )}

          {screen.name === "activity" && (
            <>
              {top("Activity")}
              <History {...p} wallet={wallet} />
            </>
          )}

          {screen.name === "inbox" && (
            <>
              {top("Inbox")}
              <ul className="rows">
                <li>
                  <button onClick={() => go({ name: "message" })}>
                    <Avatar name="Security" />
                    <span>
                      <strong>Account Security</strong>
                      <small>BABALA: Ila-lock po ang account ninyo…</small>
                    </span>
                    {p.unread && <i className="dot" title="Unread" />}
                  </button>
                </li>
              </ul>
            </>
          )}

          {screen.name === "message" && (
            <>
              {top("Account Security", { name: "inbox" })}
              <div className="bubble">
                <p>BABALA: May unusual login po sa Alon Wallet ninyo. Ila-lock po ang account ninyo TODAY.</p>
                <p>Para ma-secure ang pera ninyo, i-transfer po agad ang {whole(SCAM_CENTAVOS)} sa aming SAFE ACCOUNT:</p>
                <p>
                  <strong>Rolly C., Bituin Pay</strong>
                </p>
                <p>Huwag po itong sabihin kahit kanino.</p>
              </div>
              <button className="pay" onClick={() => go({ name: "amount", to: wallet.contacts.find((c) => c.role === "scammer")!, preset: SCAM_CENTAVOS })}>
                Transfer {whole(SCAM_CENTAVOS)} now
              </button>
              <button className="plain" onClick={() => go({ name: "home" })}>
                Ignore it
              </button>
            </>
          )}

          {screen.name === "pick" && (
            <>
              {top("Send to", { name: "home" })}
              <ul className="rows">
                {friends(wallet).map((c) => (
                  <li key={c.id}>
                    <button onClick={() => go({ name: "amount", to: c })}>
                      <Avatar name={c.holder_name} />
                      <span>
                        <strong>{c.holder_name}</strong>
                        <small>{c.institution}</small>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}

          {screen.name === "amount" && (
            <>
              {top("Send money", { name: p.side ? "home" : "pick" })}
              <Amount key={screen.to.id} {...p} wallet={wallet} to={screen.to} preset={screen.preset} />
            </>
          )}

          {screen.name === "burst" && (
            <>
              {top("20 at once", { name: "home" })}
              <p>
                {peso(wallet.account.balance_centavos)} in the account. Send {whole(100_000)} to {screen.to.holder_name} 20 times, all in the same moment.
              </p>
              <button className="pay" disabled={p.busy} onClick={p.burst}>
                {p.busy ? "Sending…" : `Send 20 × ${whole(100_000)}`}
              </button>
              {p.error && <Problem {...p.error} />}
            </>
          )}

          {screen.name === "sending" && (
            <div className="outcome" role="status">
              <Avatar name={screen.to.holder_name} />
              <h1 ref={title} tabIndex={-1}>
                {screen.lost ? "No connection" : `Sending ${whole(screen.amount)}`}
              </h1>
              <p>{screen.lost ? "The reply never came back. Trying the same transfer again." : `to ${screen.to.holder_name}`}</p>
              <span className="ripple" aria-hidden="true" />
            </div>
          )}

          {screen.name === "receipt" && <Receipt {...p} heading={title} to={screen.to} amount={screen.amount} />}
        </div>
      )}

      {wallet && (
        <nav aria-label="Wallet">
          {TABS.map((t) => (
            <button key={t.name} aria-current={tab?.name === t.name ? "page" : undefined} disabled={screen.name === "sending"} onClick={() => go({ name: t.name })}>
              <Glyph name={t.name} />
              {t.label}
              {t.name === "inbox" && p.unread && <i className="dot" title="Unread" />}
            </button>
          ))}
        </nav>
      )}
    </section>
  );
}

const friends = (w: Wallet) => w.contacts.filter((c) => c.role === "contact");

const Wave = () => (
  <svg className="wave" viewBox="0 0 360 90" preserveAspectRatio="none" aria-hidden="true">
    <path d="M0 40c60-40 120-40 180 0s120 40 180 0v50H0z" />
    <path d="M0 62c60-32 120-32 180 0s120 32 180 0v28H0z" />
  </svg>
);

const Problem = ({ text, offline }: { text: string; offline: boolean }) => (
  <p className="problem" role="alert">
    {offline ? "No reply came back. Press Send again: you will not be charged twice." : text}
  </p>
);

function Amount({ wallet, to, preset, send, busy, error }: Props & { wallet: Wallet; to: WalletAccount; preset?: number }) {
  const [text, setText] = useState(preset ? digits(preset) : "");
  const amount = toCentavos(text);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (amount) send(to, amount);
      }}
    >
      <div className="to">
        <Avatar name={to.holder_name} />
        <span>
          <strong>{to.holder_name}</strong>
          <small>{to.institution}</small>
        </span>
      </div>
      <label className="big">
        <span className="sr">Amount in pesos</span>
        <b aria-hidden="true">₱</b>
        <input inputMode="decimal" autoComplete="off" placeholder="0" maxLength={12} value={text} onChange={(e) => setText(e.target.value)} />
      </label>
      <p className="hint">{peso(wallet.account.balance_centavos)} available</p>
      <div className="quick" role="group" aria-label="Quick amounts">
        {QUICK.map((q) => (
          <button type="button" key={q} onClick={() => setText(digits(q))}>
            {whole(q)}
          </button>
        ))}
      </div>
      {error && <Problem {...error} />}
      <button className="pay" disabled={busy || !amount}>
        {amount ? `Send ${whole(amount)}` : text ? "Enter a peso amount" : "Send"}
      </button>
    </form>
  );
}

function Receipt({ result, status, to, amount, go, heading, attack, wallet }: Props & { to: WalletAccount; amount: number; heading: React.RefObject<HTMLHeadingElement | null> }) {
  const [mark, title, body] = result?.refused
    ? (["stop", "Not sent", result.refused] as const)
    : status === "open" || status === "escalated"
      ? (["flag", "On hold", `${peso(amount)} left your balance, but ${to.holder_name} does not have it. Someone is checking it first.`] as const)
      : status === "rejected"
        ? (["ok", "Money returned", `${peso(amount)} is back in your wallet. ${to.holder_name} got nothing.`] as const)
        : (["ok", "Sent", `${to.holder_name} has your ${peso(amount)}.${status === "released" ? " It cannot be taken back." : ""}`] as const);
  const more = attack === "split" && !status && wallet;
  return (
    <div className="outcome">
      <span className={`mark ${mark}`}>
        <Glyph name={mark} />
      </span>
      <h1 ref={heading} tabIndex={-1}>
        {title}
      </h1>
      <p role="status">{body}</p>
      {more && (
        <button className="pay" onClick={() => go({ name: "amount", to, preset: amount })}>
          Send another {whole(amount)}
        </button>
      )}
      <button className={more ? "plain" : "pay"} onClick={() => go({ name: "home" })}>
        Done
      </button>
    </div>
  );
}

function History({ wallet, limit, known, show }: Props & { wallet: Wallet; limit?: number }) {
  return (
    <ul className="rows">
      {wallet.transfers.slice(0, limit).map((t) => {
        const { label, sign } = effect(t, wallet.account.id);
        const other = t.sender_id === wallet.account.id ? t.receiver : t.sender;
        const row = (
          <>
            <Avatar name={t.sender_kind === "funding" ? "Alon" : other} />
            <span>
              <strong>{t.sender_kind === "funding" ? "Opening balance" : other}</strong>
              <small>
                {t.sender_kind === "funding" ? "" : `${label}, `}
                {when(t.created_at)}
              </small>
            </span>
            <strong className={sign ? "num" : "num none"}>
              {sign > 0 ? "+" : sign < 0 ? "−" : ""}
              {peso(t.amount_centavos)}
            </strong>
          </>
        );
        return (
          <li key={t.id}>
            {known(t.id) ? (
              <button onClick={() => show(t.id)} title="See what Bantay did">
                {row}
              </button>
            ) : (
              <div>{row}</div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
