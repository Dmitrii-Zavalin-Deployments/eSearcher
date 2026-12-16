// input_recorder.js
// Captures, records, and returns the user's source text / query string from chat.js
// for consumption by ePublisher's algorithms/cartridge_orchestrator.js.

const inputHistory = [];

/**
 * Records an ePublisher user input string and returns the normalized string.
 * @param {string} rawQuery - Source text or query string coming from chat.js
 * @param {Object} [meta] - Optional metadata (e.g., { source: "chat", cartridge: "epublisher_social_cartridge" })
 * @returns {string} The recorded query string
 */
export function recordInput(rawQuery, meta = {}) {
  const queryText = typeof rawQuery === "string" ? rawQuery : String(rawQuery ?? "");
  const normalized = queryText.trim();

  const entry = {
    index: inputHistory.length + 1,
    timestamp: new Date().toISOString(),
    raw: queryText,
    text: normalized,
    app: "ePublisher",
    meta,
  };

  inputHistory.push(entry);
  return normalized;
}

/**
 * Returns a shallow copy of recorded input entries if needed by algorithms.
 * @returns {Array<Object>}
 */
export function getRecordedInputs() {
  return [...inputHistory];
}

/**
 * Clears in-memory recorded inputs (e.g., on cache clear / reset).
 */
export function clearRecordedInputs() {
  inputHistory.length = 0;
}