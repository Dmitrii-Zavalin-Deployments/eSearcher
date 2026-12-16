import { logTerm } from "./logger.js";

console.log("[Module Loaded] ePublisher engine.js | Functions: bootManagerEngine, getEngine, generate");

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

    logTerm("🚀 [engine.js -> bootManagerEngine] Deterministic composition engine boot sequence initiated...");

    if (history) {
        history.innerHTML = `<div class="chat-msg chat-rob"><b>ePublisher:</b> Initializing deterministic plain-text composer... Please wait.</div>`;
        history.scrollTop = history.scrollHeight;
    }

    try {
        engineReady = true;

        if (history) {
            history.innerHTML = `<div class="chat-msg chat-rob"><b>ePublisher:</b> Deterministic plain-text composer is ready. Paste text or product details + link to compose a scannable post.</div>`;
            history.scrollTop = history.scrollHeight;
        }

        if (inputField) {
            inputField.disabled = false;
            inputField.placeholder = "Paste source text or product details + link for ePublisher...";
        }
        if (sendBtn) {
            sendBtn.disabled = false;
        }

        if (statusBadge) {
            statusBadge.className = "status-badge running";
            statusBadge.innerText = "🟢 Engine Running";
        }

        logTerm("🟢 ePublisher deterministic composition engine is online!");
    } catch (err) {
        engineReady = false;
        logTerm(`🔴 CRITICAL Engine Error: ${err.message}`);
        if (history) {
            history.innerHTML += `<div class="chat-msg chat-rob" style="color: #a61c1c;"><b>ePublisher:</b> Engine Error: ${err.message}.</div>`;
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
    throw new Error("Neural model generation is disabled in ePublisher; use the deterministic cartridge pipeline.");
}
