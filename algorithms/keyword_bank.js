// algorithms/keyword_bank.js
// Accumulates distinct primary keywords from Line 1 across iterative search rounds.

console.log("[Module Loaded] eSearcher algorithms/keyword_bank.js | Distinct-Keyword Accumulator Ready");

const seenNormalized = new Set();
const distinctKeywords = [];

/**
 * Ingests only primary keywords from Line 1 (never Line 2 synonym/variant expansions).
 * Deduplicates case-insensitively while preserving first-seen casing.
 *
 * @param {string[]} line1Keywords
 * @returns {{ added: string[], total: number, keywords: string[] }}
 */
export function recordLine1Keywords(line1Keywords) {
    const list = Array.isArray(line1Keywords) ? line1Keywords : [];
    const added = [];

    for (const rawTerm of list) {
        const cleaned = String(rawTerm ?? "").trim();
        if (!cleaned) continue;

        const key = cleaned.toLowerCase();
        if (seenNormalized.has(key)) continue;

        seenNormalized.add(key);
        distinctKeywords.push(cleaned);
        added.push(cleaned);
    }

    return {
        added,
        total: distinctKeywords.length,
        keywords: [...distinctKeywords]
    };
}

/**
 * Returns a shallow copy of all accumulated distinct keywords in discovery order.
 *
 * @returns {string[]}
 */
export function getDistinctKeywords() {
    return [...distinctKeywords];
}

/**
 * Resets the distinct keyword accumulator.
 */
export function clearDistinctKeywords() {
    seenNormalized.clear();
    distinctKeywords.length = 0;
}

/**
 * Formats accumulated distinct keywords for display or Print / Copy Keywords export.
 *
 * @param {"line" | "comma" | "newline"} [format="line"]
 * @returns {string}
 */
export function formatDistinctKeywords(format = "line") {
    if (distinctKeywords.length === 0) return "";
    if (format === "comma") return distinctKeywords.join(", ");
    if (format === "newline") return distinctKeywords.join("\n");
    return distinctKeywords.join(" ");
}
