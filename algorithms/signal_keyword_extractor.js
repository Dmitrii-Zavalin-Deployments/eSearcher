import nlp from "../vendor/compromise/builds/three/compromise-three.mjs";
import { removeStopwords, eng } from "../vendor/stopword/dist/stopword.esm.mjs";

console.log("[Module Loaded] eSearcher algorithms/signal_keyword_extractor.js | Functions: computeTermFrequencies, rankKeywords, extractTopPhrases, extractSignalKeywords, buildTwoLineQueries");

const URL_REGEX = /https?:\/\/[^\s<>"')\]]+/gi;
const MARKDOWN_LINK_REGEX = /\[[^\]]*\]\([^)]*\)/g;
const HASHTAG_REGEX = /#[A-Za-z0-9_]+/g;
const EMOJI_AND_SYMBOL_REGEX = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE00}-\u{FE0F}]/gu;
const SINGLE_TOKEN_REGEX = /^[a-z0-9]+(?:-[a-z0-9]+)*$/;

// Deterministic local synonym map for common research, technical, and search terms.
// Keys and values are strictly single tokens to avoid run-on phrases.
const DETERMINISTIC_SYNONYMS = {
    search: ["query", "lookup", "find", "scan"],
    searches: ["queries", "lookups", "findings", "scans"],
    query: ["search", "lookup", "term", "filter"],
    queries: ["searches", "lookups", "terms", "filters"],
    result: ["output", "match", "finding", "record"],
    results: ["outputs", "matches", "findings", "records"],
    text: ["content", "passage", "copy", "document"],
    engine: ["system", "tool", "solver", "processor"],
    engines: ["systems", "tools", "solvers", "processors"],
    keyword: ["term", "token", "signal", "tag"],
    keywords: ["terms", "tokens", "signals", "tags"],
    messy: ["raw", "unstructured", "noisy"],
    deterministic: ["exact", "reproducible", "rule-based"],
    signal: ["keyword", "term", "indicator", "feature"],
    signals: ["keywords", "terms", "indicators", "features"],
    generate: ["build", "create", "produce", "derive"],
    generated: ["built", "created", "produced", "derived"],
    ready: ["prepared", "available", "active"]
};

function getStopwordDensityWeight(rawItem) {
    const str = typeof rawItem === "string" ? rawItem : String(rawItem ?? "");
    const tokens = str
        .toLowerCase()
        .replace(/[^\w\s-]/g, " ")
        .split(/\s+/)
        .map((t) => t.replace(/^-+|-+$/g, ""))
        .filter((t) => t.length > 1 || /^\d+$/.test(t));

    if (tokens.length === 0) return 0.5;
    const kept = removeStopwords(tokens, eng);
    return Number((kept.length / tokens.length).toFixed(3));
}

function buildCaseMap(rawText) {
    const caseMap = new Map();
    const text = typeof rawText === "string" ? rawText : String(rawText ?? "");
    const withoutUrls = text.replace(MARKDOWN_LINK_REGEX, " ").replace(URL_REGEX, " ");
    const tokens = withoutUrls.match(/[A-Za-z0-9]+(?:[-_][A-Za-z0-9]+)*/g) || [];

    for (const tok of tokens) {
        if (!/[A-Z]/.test(tok)) continue;
        const key = tok.toLowerCase();
        const existing = caseMap.get(key);
        if (!existing) {
            caseMap.set(key, tok);
        } else if (existing === existing.toUpperCase() && tok !== tok.toUpperCase()) {
            caseMap.set(key, tok);
        }
    }

    return caseMap;
}

function restorePhraseCase(phrase, caseMap) {
    if (!phrase || !caseMap || caseMap.size === 0) return phrase;
    return phrase
        .split(/\s+/)
        .filter(Boolean)
        .map((word) => caseMap.get(word.toLowerCase()) || word)
        .join(" ");
}

function cleanCandidatePhrase(rawPhrase) {
    if (typeof rawPhrase !== "string" && typeof rawPhrase !== "number") {
        return "";
    }

    const cleaned = String(rawPhrase)
        .replace(MARKDOWN_LINK_REGEX, " ")
        .replace(URL_REGEX, " ")
        .replace(HASHTAG_REGEX, " ")
        .replace(EMOJI_AND_SYMBOL_REGEX, " ")
        .replace(/[_#`~*<>[\]{}|\\]+/g, " ")
        .replace(/[^\w\s-]/g, " ")
        .replace(/\s+/g, " ")
        .trim()
        .toLowerCase();

    if (!cleaned) return "";

    const words = cleaned
        .split(/\s+/)
        .map((w) => w.replace(/^-+|-+$/g, ""))
        .filter((w) => w.length > 1 || /^\d+$/.test(w));

    if (words.length === 0) return "";

    const filtered = removeStopwords(words, eng).filter(
        (w) => (w.length > 1 || /^\d+$/.test(w)) && !/^\d+$/.test(w)
    );

    if (filtered.length === 0) return "";

    const phrase = filtered.join(" ").trim();
    if (phrase.length < 3 || phrase.length > 64) {
        return "";
    }

    return phrase;
}

function countOccurrences(haystackLower, phraseLower) {
    if (!haystackLower || !phraseLower) return 0;
    const phraseTokens = phraseLower.split(/\s+/).filter(Boolean);
    if (phraseTokens.length === 0) return 0;

    const escapedTokens = phraseTokens.map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
    const pattern = escapedTokens.join("\\s+");
    const regex = new RegExp(`(^|[^a-z0-9])${pattern}(?=[^a-z0-9]|$)`, "gi");
    const matches = haystackLower.match(regex);
    return matches ? matches.length : 0;
}

/**
 * Computes a deterministic frequency map of non-stopword terms from text.
 *
 * @param {string} rawText
 * @returns {Map<string, number>}
 */
export function computeTermFrequencies(rawText) {
    const freqMap = new Map();
    const text = typeof rawText === "string" ? rawText : String(rawText ?? "");
    const cleanInput = text
        .replace(MARKDOWN_LINK_REGEX, " ")
        .replace(URL_REGEX, " ")
        .replace(HASHTAG_REGEX, " ")
        .replace(EMOJI_AND_SYMBOL_REGEX, " ")
        .trim();

    if (!cleanInput) {
        return freqMap;
    }

    const doc = nlp(cleanInput);
    const rawTerms = Array.isArray(doc.terms().out("array")) ? doc.terms().out("array") : [];
    const normalized = rawTerms
        .map((t) => String(t ?? "").toLowerCase().replace(/[^a-z0-9.+#-]/g, "").replace(/^[.+-]+|[.+-]+$/g, ""))
        .filter((w) => w.length > 1 || /^\d+$/.test(w));

    const meaningful = removeStopwords(normalized, eng).filter((w) => w.length > 1 || /^\d+$/.test(w));
    for (const term of meaningful) {
        freqMap.set(term, (freqMap.get(term) || 0) + 1);
    }

    return freqMap;
}

/**
 * Ranks clean noun and topic phrases using only universal linguistic signals:
 * - compromise topic/noun tagging
 * - stopword content-density ratio
 * - sublinear occurrence frequency (1 + ln(freq))
 *
 * @param {string} rawText
 * @param {Object} [options]
 * @param {number} [options.limit=8]
 * @param {boolean} [options.preserveCase=false]
 * @returns {Array<{ phrase: string, score: number, source: string }>}
 */
export function rankKeywords(rawText, options = {}) {
    const text = typeof rawText === "string" ? rawText : String(rawText ?? "");
    const limit = Number.isInteger(options.limit) && options.limit > 0 ? options.limit : 8;
    const preserveCase = Boolean(options.preserveCase);

    const cleanInput = text
        .replace(MARKDOWN_LINK_REGEX, " ")
        .replace(URL_REGEX, " ")
        .replace(EMOJI_AND_SYMBOL_REGEX, " ")
        .replace(/\s+/g, " ")
        .trim();

    if (!cleanInput) {
        return [];
    }

    const caseMap = preserveCase ? buildCaseMap(cleanInput) : null;
    const doc = nlp(cleanInput);
    const topics = Array.isArray(doc.topics().out("array")) ? doc.topics().out("array") : [];
    const nouns = Array.isArray(doc.nouns().out("array")) ? doc.nouns().out("array") : [];

    const lowerText = cleanInput.toLowerCase();
    const scoredMap = new Map();

    const addEntries = (items, isNamedTopic, sourceLabel) => {
        items.forEach((rawItem, idx) => {
            const phrase = cleanCandidatePhrase(rawItem);
            if (!phrase) return;

            const freq = countOccurrences(lowerText, phrase);
            const tfWeight = 1 + Math.log(Math.max(1, freq));
            const wordCount = phrase.split(/\s+/).length;
            const phraseLengthFactor = 1 + Math.log(wordCount);
            const posFactor = isNamedTopic ? 1.25 : 1.0;
            const leadPositionFactor = 1 + 1 / (idx + 2);
            const stopwordWeight = getStopwordDensityWeight(rawItem);

            const score = Number(
                (tfWeight * phraseLengthFactor * posFactor * leadPositionFactor * stopwordWeight).toFixed(3)
            );

            const finalPhrase = preserveCase ? restorePhraseCase(phrase, caseMap) : phrase;
            const existing = scoredMap.get(phrase);
            if (!existing || score > existing.score) {
                scoredMap.set(phrase, {
                    phrase: finalPhrase,
                    score,
                    source: sourceLabel
                });
            }
        });
    };

    addEntries(topics, true, "topic");
    addEntries(nouns, false, "noun");

    return Array.from(scoredMap.values())
        .sort((a, b) => b.score - a.score || a.phrase.localeCompare(b.phrase))
        .slice(0, limit);
}

/**
 * Convenience helper returning just the ranked phrase strings.
 *
 * @param {string} rawText
 * @param {Object} [options]
 * @returns {string[]}
 */
export function extractTopPhrases(rawText, options = {}) {
    return rankKeywords(rawText, options)
        .map((entry) => entry.phrase)
        .filter(Boolean);
}

function isValidSingleVariant(candidate, baseLower) {
    if (!candidate || typeof candidate !== "string") return false;
    // Reject any string containing whitespace (prevents multi-word spans from becoming glued tokens)
    if (/\s/.test(candidate.trim())) return false;

    const normalized = candidate.trim().toLowerCase().replace(/[^a-z0-9-]/g, "");
    if (!normalized || normalized.length < 2) return false;
    if (!SINGLE_TOKEN_REGEX.test(normalized)) return false;

    // Guard against runaway/glued words
    if (normalized.length > Math.max(16, baseLower.length + 7)) return false;

    return normalized;
}

function collectMorphologicalVariants(word, doc) {
    const baseLower = String(word ?? "").trim().toLowerCase();
    if (!baseLower) return [];

    const variants = [];
    const seen = new Set([baseLower]);
    const maxVariants = 5;

    const addVariant = (candidate) => {
        if (variants.length >= maxVariants) return;
        const normalized = isValidSingleVariant(candidate, baseLower);
        if (!normalized || seen.has(normalized)) return;

        const filtered = removeStopwords([normalized], eng);
        if (filtered.length === 0) return;

        seen.add(normalized);
        variants.push(normalized);
    };

    // 1. Deterministic local synonyms first
    const mappedSynonyms = DETERMINISTIC_SYNONYMS[baseLower] || [];
    for (const syn of mappedSynonyms) {
        addVariant(syn);
    }

    // 2. Clean single-word inflectional forms from compromise
    try {
        const terms = doc.terms().filter((t) => t.text("normal").toLowerCase() === baseLower);
        if (terms.length > 0) {
            if (terms.nouns().length > 0) {
                for (const p of terms.nouns().toPlural().out("array")) addVariant(p);
                for (const s of terms.nouns().toSingular().out("array")) addVariant(s);
            }
            if (terms.verbs().length > 0) {
                for (const inf of terms.verbs().toInfinitive().out("array")) addVariant(inf);
                for (const ger of terms.verbs().toGerund().out("array")) addVariant(ger);
                for (const past of terms.verbs().toPastTense().out("array")) addVariant(past);
            }
        }
    } catch (_e) {
        // ignore
    }

    return variants;
}

/**
 * Extracts signal keywords and morphological/synonym variants from raw input or pasted search results.
 *
 * @param {string} rawText
 * @param {Object} [options]
 * @param {number} [options.limit=8]
 * @returns {{ keywords: string[], variantsByKeyword: Object<string, string[]> }}
 */
export function extractSignalKeywords(rawText, options = {}) {
    const text = typeof rawText === "string" ? rawText.trim() : String(rawText ?? "").trim();
    const limit = Number.isInteger(options.limit) && options.limit > 0 ? options.limit : 8;

    if (!text) {
        return { keywords: [], variantsByKeyword: {} };
    }

    const cleanInput = text
        .replace(MARKDOWN_LINK_REGEX, " ")
        .replace(URL_REGEX, " ")
        .replace(HASHTAG_REGEX, " ")
        .replace(EMOJI_AND_SYMBOL_REGEX, " ")
        .trim();

    const doc = nlp(cleanInput);
    const ranked = rankKeywords(cleanInput, { limit, preserveCase: true });

    const keywords = [];
    const seenKw = new Set();

    for (const item of ranked) {
        const parts = String(item.phrase || "")
            .split(/\s+/)
            .map((p) => p.trim())
            .filter(Boolean);
        for (const part of parts) {
            const key = part.toLowerCase();
            if (seenKw.has(key)) continue;
            const nonStop = removeStopwords([key], eng);
            if (nonStop.length === 0) continue;
            seenKw.add(key);
            keywords.push(part);
            if (keywords.length >= limit) break;
        }
        if (keywords.length >= limit) break;
    }

    if (keywords.length === 0) {
        const freqMap = computeTermFrequencies(cleanInput);
        for (const [term] of freqMap.entries()) {
            const key = term.toLowerCase();
            if (!seenKw.has(key)) {
                seenKw.add(key);
                keywords.push(term);
                if (keywords.length >= limit) break;
            }
        }
    }

    const variantsByKeyword = {};
    for (const kw of keywords) {
        variantsByKeyword[kw] = collectMorphologicalVariants(kw, doc);
    }

    return { keywords, variantsByKeyword };
}

/**
 * Formats extracted signal keywords into the 2-line search query structure:
 * - Line 1: keyword1 keyword2 keyword3 ...
 * - Line 2: [keyword1 var1 var2] [keyword2 var3 var4] ...
 *
 * @param {{ keywords?: string[], variantsByKeyword?: Object<string, string[]> }} extracted
 * @returns {{ pureLine: string, groupedLine: string }}
 */
export function buildTwoLineQueries(extracted = {}) {
    const keywords = Array.isArray(extracted.keywords) ? extracted.keywords.filter(Boolean) : [];
    const variantsByKeyword = extracted.variantsByKeyword || {};

    if (keywords.length === 0) {
        return { pureLine: "", groupedLine: "" };
    }

    const pureLine = keywords.join(" ");
    const groupedLine = keywords
        .map((kw) => {
            const variants = Array.isArray(variantsByKeyword[kw]) ? variantsByKeyword[kw] : [];
            const groupTerms = [kw, ...variants];
            return `[${groupTerms.join(" ")}]`;
        })
        .join(" ");

    return { pureLine, groupedLine };
}
