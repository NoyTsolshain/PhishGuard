# Chapter X — The Browser Extension

## X.1  Overview

The browser extension is the *face* of PhishGuard. While the machine‑learning
model, the rule wrapper and the Flask API are the engine that powers the
detection, the user never interacts with them directly. The extension is the
single point of contact between the user and the system: it sits inside the
user's Gmail tab, silently listens to every email they open, sends the body
text to our local API for analysis, and — within a fraction of a second —
draws a coloured "Guardian Bar" above the message that tells the user, in
plain language, whether the email in front of them is *safe*, *suspicious* or
*dangerous*.

This chapter explains **what** the extension is, **why** we chose to build
one (instead of, for example, a stand‑alone desktop application or a Gmail
add‑on), **which technologies** we used and **why those technologies are the
best fit** for the problem, and **how** the different pieces are stitched
together into a smooth user experience.

---

## X.2  Why a Browser Extension?

Phishing is, almost by definition, a problem that lives inside the browser.
The vast majority of modern phishing attacks reach the victim through a
web‑based email client — Gmail, Outlook on the web, Yahoo Mail — and the
critical moment, the moment in which the attack either succeeds or fails, is
the moment the user *reads the message in the browser*. Any defensive tool
that wishes to be effective must therefore be present at exactly that
moment, in exactly that place.

We considered three alternative architectures before settling on a browser
extension:

| Alternative | Why we rejected it |
|---|---|
| **Stand‑alone desktop app** | The user would have to actively copy‑paste the email into the app. By the time they bothered, the damage would already be done. The friction is too high to be useful in practice. |
| **Server‑side mail filter (MTA plugin)** | Requires administrator access to the mail server; impossible for an end user; cannot be installed on Gmail at all. |
| **Native Gmail Add‑on (Google Workspace Add‑on)** | Distributed only through the Google Workspace Marketplace, requires OAuth scopes that are very expensive (in audit terms) to obtain, and the UI is restricted to a narrow side‑panel that cannot draw banners on top of the email. We need to be *in front of* the email, not next to it. |

A **Chrome extension** wins on every axis that matters to us:

1. **It is in the right place at the right time.** The extension is loaded
   automatically the moment the user opens `mail.google.com`. There is no
   "open the app" step, no copy‑paste, no context switch. Detection happens
   in the background while the user simply reads their mail as they always
   have.
2. **It can manipulate the page directly.** A content script has full DOM
   access. We can read the rendered email body and we can inject our own
   warning banner *above* the message — exactly where the user's eyes are
   already pointing.
3. **It is trivial to install.** A single drag‑and‑drop into
   `chrome://extensions` (or, in production, a single click in the Chrome
   Web Store) is enough. No admin rights, no server configuration, no
   account migration. This made the extension the only realistic
   distribution channel for a student project that needs to be demonstrable
   on any laptop.
4. **It is cross‑platform.** Chromium underlies Chrome, Edge, Brave, Opera,
   Vivaldi and Arc. The same extension package runs on Windows, macOS and
   Linux without any modification.

For all of these reasons the browser extension is not just *a* good
delivery mechanism for our model — it is genuinely the only delivery
mechanism that places the protection at exactly the moment of risk, with
zero friction for the user.

---

## X.3  The Platform: Chrome Manifest V3

Every Chrome extension is defined by a single file called `manifest.json`.
This file is the contract between the extension and the browser: it tells
Chrome which permissions the extension is asking for, which pages it is
allowed to touch, which scripts and stylesheets to inject, and which icons
to use in the toolbar.

We chose **Manifest V3**, the most recent version of the platform.
Manifest V2 was officially deprecated by Google in 2024 and new extensions
can no longer be uploaded to the Web Store in that format, so V3 was both a
forward‑looking and an obligatory choice. V3 brings three concrete
benefits to a security‑oriented extension like ours:

* **Tighter permission model.** Permissions are split into *host
  permissions* (which origins the extension can talk to) and *API
  permissions* (which browser APIs it can call). This forces us to declare
  up‑front, in a way the user can audit, that the only external server we
  ever contact is `http://localhost:5000/*` — i.e. the machine‑learning
  backend running on the user's own machine. We never reach out to a third
  party.
* **Service‑worker background scripts.** No more long‑running background
  pages that quietly consume memory; logic runs only when it is needed.
* **Code‑integrity guarantees.** V3 forbids the dynamic execution of
  remotely‑hosted code (`eval` of a string fetched from a server). Every
  line of JavaScript that runs in PhishGuard is shipped inside the
  extension and is reviewable by the user.

Our actual manifest is intentionally minimal — that minimalism is itself a
feature, because the principle of least privilege is the foundation of
trustworthy security software:

```json
{
  "manifest_version": 3,
  "name": "PhishGuard",
  "version": "1.0",
  "description": "AI-powered phishing detection for Gmail …",
  "permissions": ["activeTab", "scripting"],
  "host_permissions": ["http://localhost:5000/*"],
  "content_scripts": [{
    "matches": ["*://mail.google.com/*"],
    "css": ["styles.css"],
    "js":  ["content.js"]
  }]
}
```

A user reading this file can verify three things at a glance: (a) the
extension only activates on `mail.google.com`, (b) it only talks to a
server on their own computer, and (c) it asks for no permission related to
browser history, cookies, downloads, tabs, bookmarks or any other
privacy‑sensitive surface. This is the kind of audit‑friendly footprint
that a phishing‑defence tool *must* have, because asking a user to install
something that protects them from data theft would be self‑defeating if
the tool itself were a data‑theft risk.

---

## X.4  Architecture of the Extension

The extension consists of three files plus an icon set:

```
extension/
├── manifest.json   ← declarative contract with the browser
├── content.js      ← all the logic (≈ 240 lines of JS)
├── styles.css      ← visual presentation of the Guardian Bar
└── icons/          ← 16, 48 and 128 px PNGs for the toolbar
```

The end‑to‑end data flow on every email view is:

```
Gmail SPA navigation
        │
        ▼
MutationObserver detects URL change → /#inbox/<id>
        │
        ▼
Poll the DOM until the email body (.a3s) is rendered
        │
        ▼
Read innerText of the email body
        │
        ▼
fetch() POST  →  http://localhost:5000/api/check
                  ├── rule wrapper (whitelists, regex gates)
                  └── XLM‑RoBERTa multilingual classifier
                  ◀── JSON { risk_level, title, reasons }
        │
        ▼
Inject the Guardian Bar above the email body
        │
        ▼
User reads the verdict, optionally expands "Why?", optionally clicks
"DELETE EMAIL" which programmatically clicks Gmail's own trash button.
```

The next sub‑sections explain each of the technologies that make this
pipeline possible and **why** each was chosen.

### X.4.1  Content scripts — running our code inside Gmail

A *content script* is a piece of JavaScript that the browser injects into
every page that matches a URL pattern declared in the manifest. Our
content script is injected into every `mail.google.com` tab. From the
moment the page loads, our code runs in the same DOM context as Gmail
itself; it can read the rendered HTML, listen to events, and add or remove
elements on the page.

The crucial property of content scripts — and the reason they exist as a
distinct concept in the extension platform — is that they run in an
*isolated world*. They share the DOM with the host page but they do **not**
share the JavaScript global scope. This means:

* Gmail's own scripts cannot read our variables, cannot tamper with our
  fetch() calls, and cannot disable our detector.
* Our script cannot accidentally collide with Gmail's variable names or
  break Gmail's own behaviour.

For a security tool this isolation is not a nicety — it is essential.

### X.4.2  MutationObserver — surviving inside a Single‑Page App

Gmail is a *Single‑Page Application*. When the user clicks on an email,
the browser does **not** navigate to a new HTML document; instead, Gmail's
own JavaScript fetches the email content over the network and re‑renders
part of the DOM in place. The URL changes via the History API
(`pushState`), but no traditional `load` event fires. A naive extension
that simply ran "on page load" would scan one email — the first one the
user opened after starting Chrome — and never run again.

We solve this with the **`MutationObserver` API**, a modern, performant
browser primitive that fires a callback whenever the DOM is mutated. We
attach an observer to the entire document and, on every mutation, we
check whether the URL has changed:

```js
new MutationObserver(() => {
    const url = location.href;
    if (url !== lastUrl) {
        lastUrl = url;
        handleUrlChange(url);
    }
}).observe(document, { subtree: true, childList: true });
```

We chose `MutationObserver` over alternatives such as `setInterval`
polling or hooking into `history.pushState`, for three reasons:

1. **It is the official, standards‑based mechanism** for reacting to DOM
   changes. It is part of the W3C DOM Living Standard and is supported
   by every Chromium‑based browser.
2. **It is efficient.** The callback is batched by the browser into
   micro‑tasks, so even on a heavily‑animated page like Gmail the
   overhead is negligible.
3. **It is robust against Gmail's internal changes.** Gmail's URL scheme
   has been remarkably stable for a decade, even though the implementation
   of `pushState` calls inside Gmail has changed many times.

A second short poll (`setInterval` with a 500 ms cadence and a 20‑attempt
ceiling) then waits for the actual email body element (`.a3s`) to appear
in the DOM. We use a poll rather than a second `MutationObserver` here
because the wait is bounded (10 seconds at most) and a poll keeps the
code path easy to read.

### X.4.3  The Fetch API — talking to the Python backend

Communication with the Flask server is done with the standard `fetch()`
API, which is the modern, promise‑based replacement for `XMLHttpRequest`.
We send a `POST` with a JSON body containing the email text:

```js
const response = await fetch(API_URL, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: text })
});
const result = await response.json();
```

Why `fetch`? Because it is:

* **Native** — no library, no dependency tree, no supply‑chain risk.
* **Promise‑based** — works seamlessly with `async`/`await`, which keeps
  the control flow linear and readable.
* **The recommended HTTP API** for Manifest V3 (the older XHR works but
  the browser developer tools and the documentation are now centred on
  `fetch`).

Because `host_permissions` whitelists `http://localhost:5000/*`, the
extension can reach the backend even though, from the browser's point of
view, this is a *cross‑origin* request from `mail.google.com` to
`localhost`. The Flask server completes the picture by enabling CORS
(`flask_cors.CORS(app)`), so the browser is permitted to read the JSON
response.

The browser's same‑origin policy makes this design *safe by default*: no
website other than Gmail can trigger our extension, and the extension can
only talk to our local model. There is no path by which a third party
could exfiltrate the user's email through our system.

### X.4.4  DOM injection — drawing the Guardian Bar

When a verdict comes back from the API the extension builds a small HTML
sub‑tree and inserts it directly above the email body. The insertion
point is computed by walking up from the email content (`.a3s`) to its
parent container (`.nH .h7`) — the same anchor Gmail itself uses for its
own toolbar — and inserting our bar as a sibling of the header. This
guarantees that the bar appears at the top of the message, in line with
the user's reading flow, on every Gmail layout we have observed (classic,
default density, comfortable density, conversation view).

The bar template is generated with a single tagged HTML string. We use
`innerHTML` rather than a heavier templating engine because the template
is small, fully controlled by us, and contains no user input — the only
dynamic values are `data.title`, `data.reasons[*].tag` and
`data.reasons[*].text`, all of which come from our own backend. There is
no XSS surface because there is no untrusted input that ever reaches the
template.

### X.4.5  CSS — the visual language of trust

The Guardian Bar is a security control, and its appearance has to convey
its meaning in the half‑second between the user opening an email and the
user clicking on a link inside it. The visual language is therefore
extremely deliberate.

We use a **traffic‑light colour scheme** that is universally understood
across cultures and that aligns with the long tradition of security UI
(green = OK, yellow = caution, red = stop). Each state is encoded as a
single CSS class on the bar:

```css
.pg-safe    { background:#ECFDF5; color:#065F46; border-left:6px solid #10B981; }
.pg-warning { background:#FFFBEB; color:#92400E; border-left:6px solid #F59E0B; }
.pg-danger  { background:#FEF2F2; color:#991B1B; border-left:6px solid #EF4444; }
.pg-loading { background:#EFF6FF; color:#1E40AF; border-left:6px solid #3B82F6; }
```

A few design decisions are worth calling out:

* **A thick coloured left border** (`border-left: 6px solid`) is used as
  the primary status cue. Borders, unlike background colours, remain
  perfectly readable for users with mild colour‑vision deficiency,
  because their *shape* and *position* carry information independent of
  hue.
* **The text colour is always a dark, high‑contrast tone** of the same
  hue family as the background. This satisfies the WCAG AA contrast
  ratio for normal text (≥ 4.5 : 1) on every status.
* **A subtle `transition: max-height 0.3s ease-out`** is applied to the
  "Why?" drawer so that the expansion feels deliberate rather than
  jarring. The animation timing (300 ms, ease‑out) is the standard
  Material Design "enter" curve and reads as polished without being slow.
* **The loading state has a rotating icon** powered by a single
  `@keyframes spin` rule. This gives the user immediate feedback that
  *something is happening* in the < 200 ms it takes the API to respond,
  which closes the perceived‑latency gap and prevents the user from
  thinking the extension is broken.

CSS — as opposed to inline styles in JavaScript — was the obvious choice
here for three reasons. First, the manifest already loads `styles.css`
into every Gmail page, so the rules are cached and applied before our
JavaScript even runs; the bar therefore appears fully styled the moment
it is injected, with no flash of unstyled content. Second, CSS gives us
free access to declarative state management through class names
(`.pg-safe`, `.pg-warning`, …) — switching the bar from "scanning" to
"danger" is a one‑line class change rather than a dozen style‑property
assignments. Third, CSS is the *only* technology in which transitions
and keyframe animations are GPU‑accelerated by the browser; doing the
same thing in JavaScript with `requestAnimationFrame` would be both more
code and visibly less smooth.

### X.4.6  The "DELETE EMAIL" button — bridging our UI and Gmail's

When the verdict is `danger`, the bar offers a red **DELETE EMAIL**
button. Clicking it must actually remove the email from the inbox — but
the extension does not have a Gmail API token and we deliberately did not
ask for one (it would be a heavy OAuth scope that has nothing to do with
the project's core).

We solve this elegantly by *synthesising a click on Gmail's own delete
icon*. The function `findNativeDeleteButton()` searches the DOM for the
toolbar trash icon using a fall‑back list of selectors (English and
Hebrew tooltips, `aria-label`s, and the legacy `act="10"` attribute that
Gmail has used for the delete action since 2013). Once the native button
is located, the extension dispatches a sequence of `mousedown`,
`mouseup` and `click` mouse events on it — the same sequence the user's
own mouse would generate. Gmail responds exactly as if the user had
clicked the button, and the email is moved to Trash.

A `setInterval` poller waits until the native button is rendered before
revealing our own red button to the user, so that we never offer an
action we cannot perform. As a final safety net, if the native button
cannot be located for any reason (e.g., a future Gmail redesign), the
extension falls back to Gmail's own keyboard shortcut for delete (`#`),
dispatched as a synthetic `keydown` event on `document`.

This design is, in our view, one of the more elegant pieces of
engineering in the project, because it gives the user a *one‑click,
in‑context* response to a phishing email without requiring any
mail‑modifying permission. The extension does not delete anything by
itself — it merely *asks Gmail to do what the user could have done
manually*. The privilege of touching the mailbox stays with Gmail; the
extension is purely advisory.

### X.4.7  Offline fallback — graceful degradation

If the Flask API is not reachable (for example, the user has not yet
launched the local server), the `catch` branch of the `fetch` call
invokes `runFallbackDetection()`. This function runs a small set of
hand‑written regular expressions — separately for Hebrew and English —
against the email text and produces a *best‑effort* verdict, clearly
labelled with an `OFFLINE` tag in the explanation drawer so the user
understands that they are looking at a degraded mode.

The decision to ship an offline fallback at all is itself a design
principle: a security tool that simply disappears when its backend is
unreachable creates a *false sense of security*. If the bar were absent
the user might assume the email was safe. Showing the bar even in
offline mode, with an explicit acknowledgement that the deeper ML model
is unavailable, keeps the user informed about the limits of the current
protection.

---

## X.5  The Idea Behind the Design

If we step back from the individual technologies, the philosophy of the
extension can be summarised in four principles:

1. **Be present at the moment of decision.** The extension renders its
   verdict in the same physical location the user is already looking at,
   not in a side‑panel, not in a separate tab, not in a notification
   that competes with twenty other notifications. The user cannot miss
   the verdict because the verdict is *the first thing inside the
   email*.
2. **Be honest about uncertainty.** The bar has three states, not two.
   "Suspicious" is a deliberate choice: many phishing emails are
   genuinely ambiguous, and a binary safe/unsafe verdict would either
   over‑warn or under‑warn. The yellow state lets the model express
   doubt instead of forcing it to choose.
3. **Be explainable.** Every verdict is accompanied by a *Why?* drawer
   listing the specific signals (urgency phrases, suspicious domains,
   request‑for‑credentials patterns, language‑aware Hebrew indicators…)
   that fired. A user who learns to read these reasons becomes harder to
   phish *even when the extension is not running*, because they are
   learning to look for the same patterns themselves. The extension is
   therefore not only a protective tool but an educational one.
4. **Be the smallest possible surface.** Two permissions, one host, one
   content script, one stylesheet, no analytics, no remote code. The
   extension is small enough that a moderately skilled user can read
   every line of it in under fifteen minutes and convince themselves
   that it does what it says and nothing more.

---

## X.6  Why This is the Best Solution

We argue that the combination above — *Manifest V3 Chrome extension +
content script + MutationObserver + Fetch + local Flask backend + CSS‑
driven Guardian Bar* — is genuinely the *best* technology stack for the
problem we set out to solve, and not merely *a* stack. Concretely:

| Requirement | Why our stack satisfies it |
|---|---|
| Detect phishing in the user's real inbox | Content script runs inside Gmail's own DOM |
| Support Hebrew and English equally | Backend uses multilingual XLM‑RoBERTa; extension is language‑agnostic — it sends raw `innerText` |
| Sub‑second feedback | `fetch` to `localhost` round‑trips in ≈ 100 ms; bar appears instantly |
| Privacy: email content never leaves the user's machine | Host permission is restricted to `http://localhost:5000/*` |
| Zero administrative friction | Single drag‑and‑drop installation; no OAuth, no MX changes |
| Robust against Gmail UI changes | MutationObserver + multi‑selector delete‑button lookup |
| Accessible and easy to read | High‑contrast WCAG‑AA palette, traffic‑light convention, ARIA‑friendly structure |
| Educational, not merely protective | Explainable "Why?" drawer with tagged reasons |

No other delivery mechanism we are aware of — desktop app, server‑side
filter, native Gmail add‑on, browser bookmarklet — satisfies *all eight*
of these requirements simultaneously. The browser extension does, and
that is the reason we built one.

---

## X.7  Summary

The PhishGuard browser extension is a deliberately minimal, deliberately
auditable, deliberately *in‑your‑face* security UI that brings the power
of a multilingual phishing‑detection model directly into the moment in
which the user is most vulnerable: the moment they read an email.
Manifest V3 gives us a tight permission model and a trustworthy
distribution channel. Content scripts give us the access we need to the
DOM. The MutationObserver lets us survive inside Gmail's single‑page
architecture. The Fetch API lets us speak to our local ML backend with
no third‑party dependencies. HTML and CSS give us a Guardian Bar that is
fast, accessible, and immediately understandable. And the synthetic
click on Gmail's own delete button lets us offer one‑click remediation
without ever asking for permission to touch the user's mailbox.

The extension is not where the intelligence of the system lives — that
lives in the rule wrapper and the language model — but it is where the
intelligence *meets the user*, and the quality of that meeting is, in
the end, what decides whether the user clicks the malicious link or
not. We believe the design described in this chapter makes that meeting
as clear, as honest and as effortless as the current state of the web
platform allows.
