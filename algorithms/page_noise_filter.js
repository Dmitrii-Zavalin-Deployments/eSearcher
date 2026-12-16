// algorithms/page_noise_filter.js
// Cleans pasted search-results pages and messy notes before signal extraction.

console.log("[Module Loaded] eSearcher algorithms/page_noise_filter.js | Search-Result Paste Cleaner Ready");

const UI_CHROME_LINE_REGEX = /^(?:all|images|videos|news|maps|shopping|books|flights|finance|more|tools|filters?|sort(?:\s+by)?|relevance|date|about\s+[\d,.\s]+\s+results?(?:\s*\([\d.,]+\s*seconds?\))?|results?\s+\d+(?:\s*[-–]\s*\d+)?\s+of\s+[\d,]+|previous|next|page\s+\d+|sign\s+in|log\s+in|settings|privacy|terms|feedback|share|save|copy\s+link|open\s+in\s+new\s+tab|cached|similar|translate\s+this\s+page|people\s+also\s+ask|related\s+searches?|sponsored|ad)\b.*$/i;

const STANDALONE_TIMESTAMP_REGEX = /^(?:\d+\s*(?:sec|secs|second|seconds|min|mins|minute|minutes|hr|hrs|hour|hours|day|days|wk|wks|week|weeks|mo|mos|month|months|yr|yrs|year|years)\s+ago|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\s+\d{1,2}(?:,\s*\d{4})?|\d{4}-\d{2}-\d{2})$/i;

const PAGINATION_OR_SYMBOL_ONLY_REGEX = /^[<>«»‹›|•·*—–-]+$|^(?:page\s*)?\d+\s*(?:of\s*\d+)?$/i;

/**
 * Strips search-engine UI chrome, timestamps, pagination markers, and duplicate
 * boilerplate lines while preserving titles, snippets, and technical text.
 *
 * @param {string} rawText
 * @returns {string}
 */
export function filterPageNoise(rawText) {
    const input = typeof rawText === "string" ? rawText : String(rawText ?? "");
    if (!input.trim()) {
        return "";
    }

    const lines = input.replace(/\r\n?/g, "\n").split("\n");
    const seenNormalizedLines = new Set();
    const cleanedLines = [];

    for (const rawLine of lines) {
        const line = rawLine.replace(/\s+/g, " ").trim();
        if (!line) continue;

        if (UI_CHROME_LINE_REGEX.test(line)) continue;
        if (STANDALONE_TIMESTAMP_REGEX.test(line)) continue;
        if (PAGINATION_OR_SYMBOL_ONLY_REGEX.test(line)) continue;

        // Drop short single-word UI labels that carry no domain signal
        const words = line.split(/\s+/);
        if (words.length === 1 && line.length < 3) continue;

        const dedupeKey = line.toLowerCase();
        if (seenNormalizedLines.has(dedupeKey)) continue;
        seenNormalizedLines.add(dedupeKey);

        cleanedLines.push(line);
    }

    return cleanedLines.join("\n").trim();
}
