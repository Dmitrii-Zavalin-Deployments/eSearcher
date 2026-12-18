import { logTerm } from "./logger.js";
import { getEngine, bootManagerEngine } from "./engine.js";
import { recordInput } from "./input_recorder.js";
import { runCartridge, cartridgeMeta } from "./algorithms/query_orchestrator.js";
import { markLineCopied, buildKeywordsPrintDump } from "./workbench_state.js";

console.log("[Module Loaded] eSearcher chat.js | Functions: sendChatMessage, handleChatKeydown, downloadChatAsTxt, printDistinctKeywords");

let isExecuting = false;
let previousDistinctSet = null;

const WORKFLOW_NOTE_TEXT =
    'Workflow: Manually open a search engine in a separate tab, copy a query line above, paste it into the search engine in a separate tab, search, copy all the output from the search engine, paste it into the next query for eSearcher and click "Generate Queries".';

const SATURATION_THRESHOLD = 0.05;

export function handleChatKeydown(event) {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        sendChatMessage();
    }
}

async function copyTextToClipboard(text, buttonEl) {
    const cleanText = String(text ?? "");
    if (!cleanText) return false;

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
    logTerm(copied ? "📋 Copied to clipboard." : "⚠ Clipboard copy fallback failed.");
    return copied;
}

function getDistinctKeywordTokens() {
    const rawDump = String(buildKeywordsPrintDump("line") ?? "");
    const normalizedBody = rawDump
        .replace(/^eSearcher Distinct Keywords(?:\s*\(\d+\))?\s*/i, "")
        .trim();
    if (!normalizedBody) return [];
    return normalizedBody
        .split(/\s+/)
        .map((t) => t.trim())
        .filter(Boolean);
}

function evaluateSaturationDelta() {
    const currentTokens = getDistinctKeywordTokens();
    const currentSet = new Set(currentTokens.map((t) => t.toLowerCase()));

    if (previousDistinctSet === null) {
        previousDistinctSet = currentSet;
        return { isSaturated: false, newCount: currentSet.size, prevCount: 0, ratio: 1 };
    }

    const prevCount = previousDistinctSet.size;
    let newCount = 0;
    for (const tok of currentSet) {
        if (!previousDistinctSet.has(tok)) {
            newCount += 1;
        }
    }

    const ratio = prevCount > 0 ? newCount / prevCount : 0;
    const isSaturated = prevCount > 0 && ratio < SATURATION_THRESHOLD;

    previousDistinctSet = currentSet;
    return { isSaturated, newCount, prevCount, ratio };
}

function syncDistinctKeywordsPanel() {
    const bankBox = document.getElementById("distinct-keywords-list");
    if (!bankBox) return;
    bankBox.textContent = buildKeywordsPrintDump("line");
}

export async function printDistinctKeywords() {
    const dumpText = buildKeywordsPrintDump("newline");
    await copyTextToClipboard(dumpText, null);

    const history = document.getElementById("chat-history");
    if (history) {
        const printDiv = document.createElement("div");
        printDiv.className = "chat-msg chat-esearcher";
        printDiv.innerHTML = `<b>eSearcher Distinct Keywords:</b><div class="esearcher-query-output">${escapeHtml(dumpText)}</div>`;
        history.appendChild(printDiv);
        history.scrollTop = history.scrollHeight;
    }

    logTerm("🖨 Distinct keywords prepared and copied.");
}

async function executeSearcherRun({ sourceQuery, targetReplyDiv }) {
    const inputField = document.getElementById("chat-input");
    const sendBtn = document.getElementById("send-btn");
    const history = document.getElementById("chat-history");

    let engine = getEngine();
    if (!engine) {
        logTerm("⚠ Query engine not ready. Booting deterministic engine...");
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
    statusDiv.innerHTML = `⚙ Generating search queries via <code>algorithms/query_orchestrator.js</code>...`;
    if (history) {
        history.appendChild(statusDiv);
        history.scrollTop = history.scrollHeight;
    }

    try {
        const recordedQuery = recordInput(sourceQuery, {
            source: "chat",
            cartridge: cartridgeMeta.id
        });

        const result = await runCartridge(recordedQuery, {
            log: logTerm
        });

        if (statusDiv.parentNode) {
            statusDiv.parentNode.removeChild(statusDiv);
        }

        const payload = typeof result === "string"
            ? { text: result, round: null }
            : (result || { text: "", round: null });

        const finalOutput = String(payload.text ?? "").trim();
        syncDistinctKeywordsPanel();
        const saturation = evaluateSaturationDelta();
        renderSearcherResponse(targetReplyDiv, finalOutput, payload.round, saturation);

        if (history) {
            if (!targetReplyDiv.parentNode) {
                history.appendChild(targetReplyDiv);
            }
            history.scrollTop = history.scrollHeight;
        }

        if (saturation.isSaturated) {
            logTerm(`ℹ Saturation notice: ${saturation.newCount}/${saturation.prevCount} new distinct keywords (<5%).`);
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

function buildLineRow({ roundId, lineKey, labelText, queryText }) {
    const rowEl = document.createElement("div");
    rowEl.className = "esearcher-line-row";

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "esearcher-action-btn copy-query-btn";
    copyBtn.dataset.defaultLabel = "Copy";
    copyBtn.textContent = "Copy";

    const textSpan = document.createElement("span");
    textSpan.className = "esearcher-line-text";
    textSpan.textContent = queryText;

    copyBtn.addEventListener("click", async () => {
        await copyTextToClipboard(queryText, copyBtn);
        if (roundId) {
            markLineCopied(roundId, lineKey);
        }
        textSpan.classList.add("esearcher-line-used");
        syncDistinctKeywordsPanel();
    });

    const tagEl = document.createElement("span");
    tagEl.className = "esearcher-line-tag";
    tagEl.textContent = labelText;

    rowEl.appendChild(copyBtn);
    rowEl.appendChild(tagEl);
    rowEl.appendChild(textSpan);
    return rowEl;
}

function buildSaturationNotice(queryText, saturation) {
    const noticeEl = document.createElement("div");
    noticeEl.className = "esearcher-saturation-notice";

    const pctLabel = `${(saturation.ratio * 100).toFixed(1)}%`;
    const titleEl = document.createElement("div");
    titleEl.className = "esearcher-saturation-title";
    titleEl.textContent = `Distinct keyword bank saturation notice (${pctLabel} new keywords added; <5% threshold).`;

    const descEl = document.createElement("div");
    descEl.className = "esearcher-saturation-desc";
    descEl.textContent =
        "Test this query directly in your search engine to inspect result links, or append focus terms (e.g., grants, funding, program) to steer into a specific angle:";

    noticeEl.appendChild(titleEl);
    noticeEl.appendChild(descEl);

    if (queryText) {
        noticeEl.appendChild(buildLineRow({
            roundId: null,
            lineKey: null,
            labelText: "Saturated",
            queryText
        }));
    }

    return noticeEl;
}

function renderSearcherResponse(replyDiv, finalOutput, round = null, saturation = null) {
    replyDiv.style.color = "";
    replyDiv.innerHTML = "";

    const headerEl = document.createElement("div");
    headerEl.innerHTML = `<b>eSearcher:</b>`;
    replyDiv.appendChild(headerEl);

    const linesContainer = document.createElement("div");
    linesContainer.className = "esearcher-query-output";

    const roundId = round?.roundId || null;
    const line1Text = round?.lines?.line1?.text ?? (String(finalOutput).split("\n")[0] || "");
    const line2Text = round?.lines?.line2?.text ?? (String(finalOutput).split("\n")[1] || "");

    if (line1Text) {
        linesContainer.appendChild(buildLineRow({
            roundId,
            lineKey: "line1",
            labelText: "Pure",
            queryText: line1Text
        }));
    }

    if (line2Text) {
        linesContainer.appendChild(buildLineRow({
            roundId,
            lineKey: "line2",
            labelText: "Synonyms",
            queryText: line2Text
        }));
    }

    if (!line1Text && !line2Text) {
        linesContainer.textContent = finalOutput;
    }

    replyDiv.appendChild(linesContainer);

    if (saturation && saturation.isSaturated) {
        const distinctBankQuery = getDistinctKeywordTokens().join(" ") || line1Text;
        replyDiv.appendChild(buildSaturationNotice(distinctBankQuery, saturation));
    }

    const noteEl = document.createElement("div");
    noteEl.className = "esearcher-workflow-note";
    noteEl.textContent = WORKFLOW_NOTE_TEXT;

    replyDiv.appendChild(noteEl);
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
    replyDiv.className = "chat-msg chat-esearcher";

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
    reportText += buildKeywordsPrintDump("newline") + "\n";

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
