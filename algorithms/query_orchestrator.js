import { extractSignalKeywords, buildTwoLineQueries } from "./signal_keyword_extractor.js";

console.log("[Module Loaded] eSearcher algorithms/query_orchestrator.js | Deterministic 2-Line Query Pipeline Ready");

export const cartridgeMeta = {
    id: "esearcher_deterministic_query_cartridge",
    name: "eSearcher Deterministic 2-Line Query Cartridge",
    version: "1.0.0"
};

/**
 * Deterministic search query generation pipeline:
 * 1. Extract signal keywords and lexical/morphological variants via compromise + stopword.
 * 2. Build 2-line output:
 *    - Line 1: pure query (keyword1 keyword2 keyword3 ...)
 *    - Line 2: synonym/variant-grouped query ([kw1 syn1 syn2 ...] [kw2 syn3 syn4 ...] ...)
 *
 * @param {string} rawInput
 * @param {Object} [context]
 * @returns {Promise<string>}
 */
export async function runCartridge(rawInput, context = {}) {
    const sourceText = typeof rawInput === "string" ? rawInput.trim() : String(rawInput ?? "").trim();
    const log = typeof context.log === "function" ? context.log : null;

    if (!sourceText) {
        return "";
    }

    const extracted = extractSignalKeywords(sourceText);
    log?.(`🧩 [NLP] Signal keywords (${extracted.keywords.length}): ${extracted.keywords.join(" ") || "none"}`);

    const { pureLine, groupedLine } = buildTwoLineQueries(extracted);
    const output = [pureLine, groupedLine].filter(Boolean).join("\n");

    log?.(`✅ Deterministic 2-line query output ready (${output.length} chars).`);
    return output;
}