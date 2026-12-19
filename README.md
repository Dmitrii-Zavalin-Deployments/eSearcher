# eSearcher — Deterministic Search Query Convergence Workbench 🔍📄

**eSearcher** is a lightweight, client-side deterministic search query generator and iterative keyword-convergence workbench built with JavaScript, `compromise`, and `stopword`. Instead of relying on cloud APIs, external inference servers, or local LLM/WebGPU models, it strips search-engine noise, extracts high-signal distinct keywords, generates `PURE` and `SYNONYMS` queries, tracks iterative keyword saturation, and runs reliably across both desktop and mobile devices.

🚀 **Live Deployment:** [https://dmitrii-zavalin-deployments.github.io/eSearcher](https://dmitrii-zavalin-deployments.github.io/eSearcher/)

---

## 🌟 Key Features

- **100% Deterministic & Zero-LLM:** Uses an isolated `compromise` stack and `stopword` filtering with zero neural models or WebGPU dependencies—every run is fast, predictable, non-hallucinatory, and repeatable.
- **Cross-Device Compatibility (Desktop & Mobile):** Runs smoothly in standard browsers on desktop workstations as well as smartphones and tablets without requiring desktop GPU/WebGPU hardware or large model downloads.
- **Iterative Query Convergence (`PURE` & `SYNONYMS`):** Generates clean single-line `PURE` queries alongside bracketed morphological `SYNONYMS` variants restricted to single-word targets to prevent cross-word bleed.
- **Non-Blocking Saturation Detection:** Monitors the accumulated `eSearcher Distinct Keywords` bank across iterations and displays a styled, non-blocking notice whenever new distinct keyword growth drops below `5%`, surfacing a one-click copyable `SATURATED` query containing the full accumulated keyword bank.
- **Human-in-the-Loop Two-Stage Protocol:** Converges on a topic's dominant technical and institutional vocabulary first, allowing you to append intent modifiers (such as `grants`, `funding`, `program`, or `rebate`) to pivot the search engine without hardcoding domain bias.
- **Local Air-Gapped Privacy:** All noise filtering, keyword extraction, terminal logs, and exported session reports happen locally in the browser with zero external API calls or data sharing.
- **Instant Automatic Boot & Cache Control:** Initializes the deterministic engine immediately with browser storage cleanup (`cache.js`) and includes a one-click **Clear Application Cache & Restart eSearcher** workflow.
- **One-Click Copy & Report Export:** Copy individual `PURE`, `SYNONYMS`, or `SATURATED` queries to the clipboard (`Copy`), print the accumulated distinct keyword bank (`printDistinctKeywords`), and export full session transcripts as `.txt` files (`downloadChatAsTxt`) while streaming diagnostics into the **System Terminal** (`logger.js`).

---

## 💻 System & Device Compatibility

Because **eSearcher** does not use WebLLM or local LLM weights, it has minimal hardware overhead:

- **Supported Devices:** Desktop PCs, laptops, tablets, and mobile phones (including Android and iOS browsers).
- **Recommended Browser:** Any modern web browser with ES Module support (Chrome, Edge, Brave, Firefox, Safari, or mobile equivalents).
- **Storage & Network:** Lightweight client-side scripts and vendored NLP modules (`compromise` and `stopword`) under `vendor/`—no multi-megabyte model shards, npm installs, or WASM LLM runtimes required.

---

## 📂 Repository Architecture

The project is structured as a lightweight modular ES Module web application:

```text
eSearcher/
├── algorithms/
│   ├── keyword_bank.js             # Distinct keyword bank accumulation & deduplication
│   ├── page_noise_filter.js        # Strips SERP navigation chrome, timestamps & page noise
│   ├── query_orchestrator.js       # Deterministic query generation pipeline orchestrator
│   └── signal_keyword_extractor.js # Term extraction, ranking & morphological variant builder
├── vendor/
│   ├── compromise/                 # Local compromise NLP library for POS & inflection tagging
│   ├── stopword/                   # Local stopword filtering library
│   └── README.md                   # Vendor components & license notes
├── app.js                          # Startup boot sequence, module badge & global UI bindings
├── cache.js                        # LocalStorage, SessionStorage, CacheStorage & IndexedDB cleanup
├── chat.js                         # Input handling, saturation notice, copy buttons & TXT export
├── engine.js                       # Deterministic query engine readiness state
├── index.html                      # Workspace layout, keyword bank panel & system terminal UI
├── input_recorder.js               # Normalizes and records incoming user text
├── logger.js                       # System Terminal formatter & base path helper
├── style.css                       # Dashboard layout, query rows, saturation alert & terminal styles
├── subroutine_runner.js            # Lightweight deterministic step runner utility
├── workbench_state.js              # Round tracking, copied-line state & keyword dump formatting
├── LICENSE                         # GNU AGPL-3.0 License
└── README.md                       # Project documentation

```

---

## ⚙️ How It Works

1. **Boot & Storage Hygiene (`app.js`, `cache.js`, `engine.js`):** Initializes the deterministic query engine and binds UI controls with local browser storage hygiene.
2. **Input Recording & Noise Filtering (`chat.js`, `input_recorder.js`, `algorithms/page_noise_filter.js`):** Records raw pasted text or search-engine output via `recordInput()` and strips recurring SERP chrome and boilerplate.
3. **Keyword Extraction & Bank Accumulation (`algorithms/signal_keyword_extractor.js`, `algorithms/keyword_bank.js`, `algorithms/query_orchestrator.js`):** Ranks signal terms using `compromise` and `stopword`, updates the accumulated distinct keyword bank, and produces copyable `PURE` and `SYNONYMS` query rows.
4. **Iterative Saturation & Pivot (`chat.js`, `workbench_state.js`):** From Round 2 onward, compares newly added distinct keywords against the previous round. When growth drops below `5%`, a non-blocking **Saturation Notice** renders with a copyable `SATURATED` row containing the full accumulated keyword bank—letting you inspect search results directly or append intent modifiers (e.g., `grants`, `funding`, `program`).

---

## 📜 Licenses & Attribution

* **Codebase:** This project's source code is open-source and licensed under the **GNU Affero General Public License v3.0 (AGPL-3.0)**. See the [LICENSE](https://www.google.com/search?q=https://github.com/Dmitrii-Zavalin-Deployments/eSearcher/blob/main/LICENSE) file for full details.
* **Vendor Dependencies (`vendor/`):** Third-party NLP libraries bundled under `vendor/` (`compromise` and `stopword`) are distributed under their respective open-source licenses (MIT License). See the [vendor/README.md](https://www.google.com/search?q=https://github.com/Dmitrii-Zavalin-Deployments/eSearcher/blob/main/vendor/README.md) file for details.