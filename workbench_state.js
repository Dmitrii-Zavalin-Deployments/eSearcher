// workbench_state.js
// Tracks per-line copy/grey-out state, round history, and Distinct Keyword Bank coordination.

import {
    recordLine1Keywords,
    getDistinctKeywords,
    clearDistinctKeywords,
    formatDistinctKeywords
} from "./algorithms/keyword_bank.js";

console.log("[Module Loaded] eSearcher workbench_state.js | Session & Per-Line State Helper Ready");

const rounds = new Map();
let roundCounter = 0;

/**
 * Creates and records a new search query round in session state.
 * Only primary Line 1 keywords are fed into the Distinct Keyword Bank.
 *
 * @param {Object} payload
 * @param {string} payload.pureLine
 * @param {string} payload.groupedLine
 * @param {string[]} [payload.keywords=[]]
 * @returns {{
 *   roundId: string,
 *   index: number,
 *   createdAt: string,
 *   lines: {
 *     line1: { text: string, greyedOut: boolean, copyCount: number },
 *     line2: { text: string, greyedOut: boolean, copyCount: number }
 *   },
 *   bankUpdate: { added: string[], total: number, keywords: string[] }
 * }}
 */
export function createQueryRound({ pureLine = "", groupedLine = "", keywords = [] } = {}) {
    roundCounter += 1;
    const roundId = `round_${roundCounter}`;
    const line1Text = String(pureLine ?? "").trim();
    const line2Text = String(groupedLine ?? "").trim();
    const primaryKeywords = Array.isArray(keywords)
        ? keywords
        : line1Text.split(/\s+/).filter(Boolean);

    const bankUpdate = recordLine1Keywords(primaryKeywords);

    const round = {
        roundId,
        index: roundCounter,
        createdAt: new Date().toISOString(),
        lines: {
            line1: {
                text: line1Text,
                greyedOut: false,
                copyCount: 0
            },
            line2: {
                text: line2Text,
                greyedOut: false,
                copyCount: 0
            }
        },
        bankUpdate
    };

    rounds.set(roundId, round);
    return round;
}

/**
 * Marks a specific line ("line1" or "line2") in a round as greyedOut/used
 * while still allowing subsequent re-copies.
 *
 * @param {string} roundId
 * @param {"line1" | "line2"} lineKey
 * @returns {Object | null}
 */
export function markLineCopied(roundId, lineKey) {
    const round = rounds.get(roundId);
    if (!round) return null;

    const lineState = round.lines?.[lineKey];
    if (!lineState) return null;

    lineState.greyedOut = true;
    lineState.copyCount += 1;
    recordLine1Keywords(round.bankUpdate?.keywords || []);

    return {
        roundId: round.roundId,
        lineKey,
        greyedOut: lineState.greyedOut,
        copyCount: lineState.copyCount,
        text: lineState.text
    };
}

/**
 * Retrieves a round state snapshot by ID.
 *
 * @param {string} roundId
 * @returns {Object | null}
 */
export function getQueryRound(roundId) {
    return rounds.get(roundId) || null;
}

/**
 * Returns all recorded rounds in creation order.
 *
 * @returns {Array<Object>}
 */
export function getAllQueryRounds() {
    return Array.from(rounds.values());
}

/**
 * Returns current distinct keywords from the bank.
 *
 * @returns {string[]}
 */
export function getBankKeywords() {
    return getDistinctKeywords();
}

/**
 * Builds a formatted plain-text dump of distinct keywords for Print / Copy Keywords actions.
 *
 * @param {"line" | "comma" | "newline"} [format="newline"]
 * @returns {string}
 */
export function buildKeywordsPrintDump(format = "newline") {
    const keywords = getDistinctKeywords();
    const header = `eSearcher Distinct Keywords (${keywords.length})`;
    const body = formatDistinctKeywords(format) || "(none)";
    return `${header}\n${body}`;
}

/**
 * Resets session round history and clears the Distinct Keyword Bank.
 */
export function resetWorkbenchState() {
    rounds.clear();
    roundCounter = 0;
    clearDistinctKeywords();
}
