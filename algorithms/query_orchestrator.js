import { filterPageNoise } from "./page_noise_filter.js";
import { extractSignalKeywords, buildTwoLineQueries } from "./signal_keyword_extractor.js";
import { createQueryRound } from "../workbench_state.js";

console.log("[Module Loaded] eSearcher algorithms/query_orchestrator.js | Deterministic 2-Line Query Pipeline Ready");

export const cartridgeMeta = {
    id: "esearcher_deterministic_query_cartridge",
    name: "eSearcher Deterministic 2-Line Query Cartridge",
    version: "1.0.0"
};

/**
 * Deterministic search query generation pipeline:
 * 1. Strip pasted search-page UI chrome and duplicate noise via page_noise_filter.js.
 * 2. Extract signal keywords and lexical/morphological variants via compromise + stopword.
 * 3. Build 2-line output:
 *    - Line 1: pure query (keyword1 keyword2 keyword3 ...)
 *    - Line 2: synonym/variant-grouped query ([kw1 syn1 syn2 ...] [kw2 syn3 syn4 ...] ...)
 * 4. Record the round and feed ONLY Line 1 primary keywords into the Distinct Keyword Bank.
 *
 * @param {string} rawInput
 * @param {Object} [context]
 * @returns {Promise<{ text: string, round: Object | null }>}
 */
export async function runCartridge(rawInput, context = {}) {
    const sourceText = typeof rawInput === "string" ? rawInput.trim() : String(rawInput ?? "").trim();
    const log = typeof context.log === "function" ? context.log : null;

    if (!sourceText) {
        return { text: "", round: null };
    }

    const cleanedText = filterPageNoise(sourceText);
    log?.(`🧹 [NoiseFilter] Cleaned input (${sourceText.length} -> ${cleanedText.length} chars).`);

    const analysisInput = cleanedText || sourceText;
    const extracted = extractSignalKeywords(analysisInput);
    log?.(`🧩 [NLP] Signal keywords (${extracted.keywords.length}): ${extracted.keywords.join(" ") || "none"}`);

    const { pureLine, groupedLine } = buildTwoLineQueries(extracted);
    const round = createQueryRound({
        pureLine,
        groupedLine,
        keywords: extracted.keywords
    });

    log?.(`🏦 [KeywordBank] Recorded ${round.bankUpdate.added.length} new Line 1 keyword(s) (total: ${round.bankUpdate.total}).`);

    const output = [pureLine, groupedLine].filter(Boolean).join("\n");
    log?.(`✅ Deterministic 2-line query output ready (${output.length} chars).`);

    return {
        text: output,
        round
    };
}
