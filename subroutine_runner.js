// subroutine_runner.js
// Lightweight deterministic step runner utility for ePublisher.

console.log("[Module Loaded] ePublisher subroutine_runner.js | Deterministic Step Runner Ready");

/**
 * Creates a deterministic step runner with optional logging.
 *
 * @param {Object} [options]
 * @param {Function} [options.log] - Optional logger function writing to System Terminal
 */
export function createSubroutineRunner({ log } = {}) {
  const emitLog = (msg) => {
    if (typeof log === "function") {
      log(msg);
    }
  };

  /**
   * Executes a synchronous or async deterministic step function and logs timing.
   *
   * @param {string} stepName
   * @param {Function} stepFn
   * @returns {Promise<*>}
   */
  async function runStep(stepName, stepFn) {
    if (typeof stepFn !== "function") {
      throw new Error("ePublisher subroutine_runner.js requires a valid step function.");
    }

    const label = stepName ? ` [${stepName}]` : "";
    emitLog(`⚙️ ePublisher deterministic step${label} started.`);

    const startMs = performance.now();
    const result = await stepFn();
    const elapsedMs = Math.round(performance.now() - startMs);

    emitLog(`✅ ePublisher deterministic step${label} completed in ${elapsedMs} ms.`);
    return result;
  }

  return {
    runStep,
  };
}
