import { logTerm } from "./logger.js";
import { getEngine, bootManagerEngine } from "./engine.js";
import { recordInput } from "./input_recorder.js";
import { runCartridge, cartridgeMeta } from "./algorithms/query_orchestrator.js";

console.log("[Module Loaded] eSearcher chat.js | Functions: sendChatMessage, handleChatKeydown, downloadChatAsTxt");

let isExecuting = false;

export function handleChatKeydown(event) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        sendChatMessage();
    }
}

async function copyPostToClipboard(text, buttonEl) {
    const cleanText = String(text ?? "");
    if (!cleanText) return;

    let copied = false;
    try {
        if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
            await navigator.clipboard.writeText(cleanText);
            copied = true;
        }
    } catch (_err) {
        copied = false;
    }

    if (!copied) {
        try {
            const ta = document.createElement("textarea");
            ta.value = cleanText;
            ta.setAttribute("readonly", "");
            ta.style.position = "fixed";
            ta.style.opacity = "0";
            document.body.appendChild(ta);
            ta.select();
            copied = document.execCommand("copy");
            document.body.removeChild(ta);
        } catch (_err2) {
            copied = false;
        }
    }

    if (buttonEl) {
        const originalLabel = buttonEl.dataset.defaultLabel || "Copy";
        buttonEl.textContent = copied ? "Copied!" : "Copy failed";
        setTimeout(() => {
            buttonEl.textContent = originalLabel;
        }, 1600);
    }
    logTerm(copied ? "📋 Copied to clipboard." : "⚠️ Clipboard copy fallback failed.");
}

async function executeSearcherRun({ sourceQuery, targetReplyDiv }) {
    const inputField = document.getElementById("chat-input");
    const sendBtn = document.getElementById("send-btn");
    const history = document.getElementById("chat-history");

    let engine = getEngine();
    if (!engine) {
        logTerm("⚠️ Query engine not ready. Booting deterministic engine...");
        await bootManagerEngine();
        engine = getEngine();
        if (!engine) {
            targetReplyDiv.style.color = "#a61c1c";
            targetReplyDiv.innerHTML = `<b>eSearcher:</b> Deterministic query engine is unavailable.`;
            if (history) history.scrollTop = history.scrollHeight;
            return;
        }
    }

    isExecuting = true;
    if (inputField) inputField.disabled = true;
    if (sendBtn) sendBtn.disabled = true;

    const statusDiv = document.createElement("div");
    statusDiv.className = "chat-msg chat-system";
    statusDiv.style.cssText = "color: #64748b; font-style: italic; margin: 4px 0;";
    statusDiv.innerHTML = `⚙️ Generating search queries via <code>algorithms/query_orchestrator.js</code>...`;
    if (history) {
        history.appendChild(statusDiv);
        history.scrollTop = history.scrollHeight;
    }

    try {
        const recordedQuery = recordInput(sourceQuery, {
            source: "chat",
            cartridge: cartridgeMeta.id
        });

        const resultText = await runCartridge(recordedQuery, {
            log: logTerm
        });

        if (statusDiv.parentNode) {
            statusDiv.parentNode.removeChild(statusDiv);
        }

        const finalOutput = String(resultText ?? "").trim();
        renderSearcherResponse(targetReplyDiv, finalOutput);

        if (history) {
            if (!targetReplyDiv.parentNode) {
                history.appendChild(targetReplyDiv);
            }
            history.scrollTop = history.scrollHeight;
        }

        logTerm(`✅ eSearcher output ready (${finalOutput.length} chars).`);
    } catch (err) {
        if (statusDiv.parentNode) {
            statusDiv.parentNode.removeChild(statusDiv);
        }
        logTerm(`🔴 Execution Error: ${err.message}`);
        targetReplyDiv.style.color = "#a61c1c";
        targetReplyDiv.innerHTML = `<b>eSearcher:</b> ${escapeHtml(err.message)}`;
        if (history) {
            if (!targetReplyDiv.parentNode) {
                history.appendChild(targetReplyDiv);
            }
            history.scrollTop = history.scrollHeight;
        }
    } finally {
        isExecuting = false;
        if (inputField) {
            inputField.disabled = false;
            inputField.focus();
        }
        if (sendBtn) sendBtn.disabled = false;
    }
}

function renderSearcherResponse(replyDiv, finalOutput) {
    replyDiv.style.color = "";
    replyDiv.innerHTML = "";

    const headerEl = document.createElement("div");
    headerEl.innerHTML = `<b>eSearcher:</b>`;

    const postBodyEl = document.createElement("div");
    postBodyEl.className = "esearcher-query-output";
    postBodyEl.style.cssText = "white-space: pre-line; margin: 6px 0 10px 0;";
    postBodyEl.textContent = finalOutput;

    const actionsEl = document.createElement("div");
    actionsEl.className = "esearcher-query-actions";
    actionsEl.style.cssText = "display: flex; gap: 8px; margin-top: 6px;";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "esearcher-action-btn copy-query-btn";
    copyBtn.dataset.defaultLabel = "Copy";
    copyBtn.textContent = "Copy";
    copyBtn.addEventListener("click", () => {
        copyPostToClipboard(finalOutput, copyBtn);
        postBodyEl.style.opacity = "0.45";
    });

    actionsEl.appendChild(copyBtn);

    replyDiv.appendChild(headerEl);
    replyDiv.appendChild(postBodyEl);
    replyDiv.appendChild(actionsEl);
}

export async function sendChatMessage() {
    if (isExecuting) return;

    const inputField = document.getElementById("chat-input");
    const history = document.getElementById("chat-history");
    if (!inputField || !history) return;

    const rawQuery = inputField.value;
    const trimmedQuery = rawQuery.trim();
    if (!trimmedQuery) return;

    logTerm(`💬 [chat.js -> sendChatMessage] Source submitted to ${cartridgeMeta.name}.`);
    history.innerHTML += `<div class="chat-msg chat-user"><b>You:</b> ${escapeHtml(trimmedQuery)}</div>`;
    inputField.value = "";
    history.scrollTop = history.scrollHeight;

    const replyDiv = document.createElement("div");
    replyDiv.className = "chat-msg chat-rob";

    await executeSearcherRun({
        sourceQuery: trimmedQuery,
        targetReplyDiv: replyDiv
    });
}

export function downloadChatAsTxt() {
    logTerm("📥 [chat.js -> downloadChatAsTxt] Exporting workspace report...");
    const historyDiv = document.getElementById("chat-history");
    const msgs = historyDiv ? historyDiv.getElementsByClassName("chat-msg") : [];
    if (!msgs || msgs.length <= 1) {
        alert("No workspace output to export yet!");
        return;
    }

    let reportText = "--- eSearcher Session Report ---\nGenerated: " + new Date().toISOString() + "\n\n";
    for (const msg of msgs) {
        reportText += msg.innerText + "\n\n";
    }

    const blob = new Blob([reportText], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `esearcher_report_${Date.now()}.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    logTerm("📥 Report exported as TXT.");
}

function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, (m) => ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#039;"
    })[m]);
}