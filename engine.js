import { logTerm } from "./logger.js";

console.log("[Module Loaded] eSearcher engine.js | Functions: bootManagerEngine, getEngine, generate");

let engineReady = false;
let isBooting = false;

export async function bootManagerEngine() {
    if (isBooting) return;
    isBooting = true;

    const history = document.getElementById("chat-history");
    const inputField = document.getElementById("chat-input");
    const sendBtn = document.getElementById("send-btn");
    const statusBadge = document.getElementById("engine-status-badge");

    if (statusBadge) {
        statusBadge.className = "status-badge loading";
        statusBadge.innerText = "⏳ Engine Booting...";
    }

    logTerm("🚀 [engine.js -> bootManagerEngine] Deterministic query engine boot sequence initiated...");

    if (history) {
        history.innerHTML = `<div class="chat-msg chat-esearcher"><b>eSearcher:</b> Initializing deterministic query engine... Please wait.</div>`;
        history.scrollTop = history.scrollHeight;
    }

    try {
        engineReady = true;

        if (history) {
            history.innerHTML = `<div class="chat-msg chat-esearcher"><b>eSearcher:</b> Deterministic query engine is ready. Paste messy text or search results to generate queries.</div>`;
            history.scrollTop = history.scrollHeight;
        }

        if (inputField) {
            inputField.disabled = false;
            inputField.placeholder = "Paste messy text or search results for eSearcher...";
        }
        if (sendBtn) {
            sendBtn.disabled = false;
        }

        if (statusBadge) {
            statusBadge.className = "status-badge running";
            statusBadge.innerText = "🟢 Engine Running";
        }

        logTerm("🟢 eSearcher deterministic query engine is online!");
    } catch (err) {
        engineReady = false;
        logTerm(`🔴 CRITICAL Engine Error: ${err.message}`);
        if (history) {
            history.innerHTML += `<div class="chat-msg chat-esearcher" style="color: #a61c1c;"><b>eSearcher:</b> Engine Error: ${err.message}.</div>`;
            history.scrollTop = history.scrollHeight;
        }
        if (statusBadge) {
            statusBadge.className = "status-badge error";
            statusBadge.innerText = "🔴 Boot Failed";
        }
    } finally {
        isBooting = false;
    }
}

export function getEngine() {
    return engineReady ? { ready: true, mode: "deterministic" } : null;
}

export async function generate() {
    throw new Error("Neural model generation is disabled in eSearcher; use the deterministic query pipeline.");
}