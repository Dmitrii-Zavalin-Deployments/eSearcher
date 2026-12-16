import { extractLinks, buildPlainTextDraft, sanitizePlainTextPost } from "./post_composer.js";

console.log("[Module Loaded] ePublisher algorithms/cartridge_orchestrator.js | Deterministic Plain-Text & Link Pipeline Ready");

export const cartridgeMeta = {
    id: "epublisher_deterministic_plain_text_cartridge",
    name: "ePublisher Deterministic Plain-Text & Link Cartridge",
    version: "1.0.0"
};

/**
 * Deterministic plain-text post composition pipeline:
 * 1. Extract unique HTTP/HTTPS links via regex ([] if none) and strip links/noise from text.
 * 2. Use compromise + stopword to rank key topics/words, preserve input casing, and assemble scannable plain-text phrases.
 * 3. Append extracted links cleanly below a blank line if any exist.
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

    const links = extractLinks(sourceText);
    log?.(`🔗 [Regex] Extracted ${links.length} link(s).`);

    const built = buildPlainTextDraft(sourceText, { links });
    log?.(`🧩 [NLP] Top phrases: ${built.topPhrases.join(" | ") || "none"}`);
    log?.(`📊 [NLP] Top words: ${built.topWords.map((w) => `${w.word}(${w.count})`).join(", ") || "none"}`);

    const output = sanitizePlainTextPost(built.draft, {
        links,
        fallbackText: built.draft
    });

    log?.(`✅ Deterministic plain-text output ready (${output.length} chars).`);
    return output;
}
