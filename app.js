import { logTerm } from "./logger.js";
import { purgeStorageOnly, wipeWebGPUCache } from "./cache.js";
import { bootManagerEngine } from "./engine.js";
import { sendChatMessage, handleChatKeydown, downloadChatAsTxt, printDistinctKeywords } from "./chat.js";
import { cartridgeMeta } from "./algorithms/query_orchestrator.js";

console.log("[Module Loaded] eSearcher app.js | Initializing Automatic Boot Sequence");

window.sendChatMessage = sendChatMessage;
window.handleChatKeydown = handleChatKeydown;
window.wipeWebGPUCache = wipeWebGPUCache;
window.downloadChatAsTxt = downloadChatAsTxt;
window.printDistinctKeywords = printDistinctKeywords;

function updateModuleBadge() {
    const moduleBadge = document.getElementById("module-status");
    if (!moduleBadge) return;

    const modName = cartridgeMeta?.name || "query_orchestrator.js";
    const modVersion = cartridgeMeta?.version ? ` v${cartridgeMeta.version}` : "";
    moduleBadge.className = "status-badge running";
    moduleBadge.innerText = `🧩 ${modName}${modVersion}`;
    logTerm(`🧩 Active logic module loaded: algorithms/query_orchestrator.js (${modName}${modVersion}).`);
}

// Automatic sequential boot sequence on page load
async function autoBootSequence() {
    logTerm("🏁 [app.js -> autoBootSequence] Starting eSearcher automated startup flow...");

    updateModuleBadge();

    // Step 1: Purge browser storage & caches
    await purgeStorageOnly();

    // Step 2: Boot deterministic query engine
    await bootManagerEngine();
}

// Trigger automatically when DOM is ready
if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", autoBootSequence);
} else {
    autoBootSequence();
}
