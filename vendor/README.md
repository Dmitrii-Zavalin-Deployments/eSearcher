# Vendor Dependencies & Third-Party Assets

This directory contains third-party software modules, compiled WebAssembly binaries, pre-quantized machine learning model weights, local NLP libraries, and static publishing lexicons/templates integrated into the **ePublisher** client-side AI system.

These assets have been vendored directly into this repository to ensure high system stability, eliminate runtime external network or API dependency risks, and avoid high volume/overhead request traffic to upstream original repositories during client-side WebGPU engine initialization and text processing.

---

## Included Components & License Compliance

### 1. WebLLM Engine & Compute Binary
- **Component:** `@mlc-ai/web-llm` JavaScript runtime (`vendor/webllm/index.js`) & WebGPU shader binary (`vendor/webllm/Qwen2-0.5B-Instruct-q4f16_1_cs1k-webgpu.wasm`)
- **Source:** [MLC AI / WebLLM](https://github.com/mlc-ai/web-llm) & [MLC AI Binary Libs](https://github.com/mlc-ai/binary-mlc-llm-libs)
- **License:** [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
- **Description:** Provides the client-side WebGPU and WebAssembly (WASM) execution engine and shader library for running large language models directly inside web browsers.

### 2. Qwen 2 0.5B Instruct (Pre-quantized MLC Weights)
- **Component:** Model configuration, tokenizer assets, and quantized parameter shards (`vendor/qwen2-0.5b/`)
- **Original Model Authors:** Alibaba Cloud / Qwen Team ([Qwen2-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2-0.5B-Instruct))
- **Quantized Format Source:** MLC AI ([mlc-ai/Qwen2-0.5B-Instruct-q4f16_1-MLC](https://huggingface.co/mlc-ai/Qwen2-0.5B-Instruct-q4f16_1-MLC))
- **License:** [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0)
- **Quantization Format:** `q4f16_1` (4-bit quantization with float16 scale execution)
- **Description:** Pre-quantized neural network weight shards loaded dynamically by the WebLLM runtime via direct client-side HTTP requests.

### 3. Stopword Removal Library (`stopword`)
- **Component:** Local stopword filtering module (`vendor/stopword/`) — Version `3.1.5`
- **Source:** [stopword on npm](https://www.npmjs.com/package/stopword)
- **License:** [MIT License](https://opensource.org/licenses/MIT) (see `vendor/stopword/LICENSE` or `vendor/stopword/package.json`)
- **Description:** Provides deterministic client-side stopword filtering to strip low-signal filler words prior to keyword and topic scoring without external network calls.

### 4. Client-Side NLP Library (`compromise`)
- **Component:** Local natural language processing toolkit (`vendor/compromise/`) — Version `14.21.0`
- **Source:** [compromise on npm](https://www.npmjs.com/package/compromise)
- **License:** [MIT License](https://opensource.org/licenses/MIT) (see `vendor/compromise/LICENSE` or `vendor/compromise/package.json`)
- **Description:** Provides local client-side part-of-speech, noun, and phrase inspection inside the browser with zero external API or network dependencies.

### 5. Local Publisher Lexicon & Templates (`vendor/publisher_lexicon/`)
- **Component:** Static local topic/keyword dictionary (`vendor/publisher_lexicon/topic_keywords.js`) and scannable post hook/CTA templates (`vendor/publisher_lexicon/post_templates.js`)
- **Source:** Authored locally for **ePublisher**
- **License:** Distributed with the **ePublisher** repository ([GNU AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html))
- **Description:** Provides constant local topic triggers, audience search keywords, hashtags, and post framing templates designed for rapid visual scanning and end-of-post product links without live web searches or external APIs.

---

## Legal & Distribution Summary

Third-party WebLLM runtime and `Qwen2-0.5B-Instruct` MLC weight components are distributed under the **Apache License 2.0** (`http://www.apache.org/licenses/LICENSE-2.0`), `stopword` (`3.1.5`) and `compromise` (`14.21.0`) are distributed under the **MIT License**, and local **ePublisher** lexicon/template modules are distributed under the repository's **GNU AGPL-3.0** terms (unless otherwise noted in individual component license files).

Unless required by applicable law or agreed to in writing, software distributed under these licenses is distributed on an "AS IS" BASIS, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.