from __future__ import annotations

import html
import json
import logging
from pathlib import Path
from typing import Any

logger = logging.getLogger("esearcher.html_generator")


def _safe_json_for_script(payload: dict[str, Any]) -> str:
    """Serialize JSON safely for embedding inside a <script type='application/json'> tag."""
    dumped = json.dumps(payload, indent=2, ensure_ascii=False)
    return dumped.replace("</", "<\\/")


class HTMLGenerator:
    """Renders a lightweight standalone discovery report from v2 store data."""

    def __init__(self, output_path: Path | str = Path("information.html")) -> None:
        self.output_path = Path(output_path)

    def render_html(self, store: dict[str, Any]) -> str:
        """Build standalone HTML string displaying discovered links and search provenance."""
        updated_at = html.escape(str(store.get("updated_at") or ""))
        folders = store.get("folders") if isinstance(store.get("folders"), dict) else {}
        embedded_json = _safe_json_for_script(store)

        total_links = 0
        new_links = 0
        reviewed_links = 0
        error_items = 0

        for folder_key, folder_obj in folders.items():
            if not isinstance(folder_obj, dict):
                logger.warning("Skipping non-dict folder entry '%s' during HTML render.", folder_key)
                continue
            for item in folder_obj.get("items", []):
                if not isinstance(item, dict):
                    continue
                status = str(item.get("status") or "")
                kind = str(item.get("kind") or ("link" if item.get("url") else "status"))
                if status == "error":
                    error_items += 1
                elif kind == "link" and item.get("url"):
                    total_links += 1
                    if status == "reviewed":
                        reviewed_links += 1
                    else:
                        new_links += 1

        logger.info(
            "Rendered HTML report summary: %d folder(s), %d link(s) (%d new, %d reviewed), %d error(s).",
            len(folders),
            total_links,
            new_links,
            reviewed_links,
            error_items,
        )

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>eSearcher 2.0 Discovery Report</title>
  <style>
    :root {{
      --bg: #0f172a;
      --panel: #1e293b;
      --border: #334155;
      --text: #e2e8f0;
      --muted: #94a3b8;
      --accent: #38bdf8;
      --new: #22c55e;
      --reviewed: #64748b;
      --error: #f87171;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      padding: 20px;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.45;
    }}
    header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 12px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 12px;
      margin-bottom: 16px;
    }}
    h1 {{ margin: 0; font-size: 1.25rem; }}
    .meta {{ color: var(--muted); font-size: 0.85rem; }}
    .summary {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-bottom: 16px;
      font-size: 0.9rem;
    }}
    .pill {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 16px;
    }}
    select, input {{
      background: var(--panel);
      color: var(--text);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 6px 10px;
      font-size: 0.9rem;
    }}
    input {{ min-width: 240px; flex: 1; }}
    .record {{
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 12px 14px;
      margin-bottom: 10px;
    }}
    .record-top {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      margin-bottom: 6px;
    }}
    .badge {{
      font-size: 0.75rem;
      font-weight: 600;
      text-transform: uppercase;
      padding: 2px 7px;
      border-radius: 4px;
      border: 1px solid transparent;
    }}
    .status-new {{ color: var(--new); border-color: var(--new); }}
    .status-reviewed {{ color: var(--muted); border-color: var(--reviewed); }}
    .status-error {{ color: var(--error); border-color: var(--error); }}
    .source-tag {{
      font-size: 0.75rem;
      color: var(--accent);
      background: rgba(56, 189, 248, 0.12);
      border: 1px solid rgba(56, 189, 248, 0.35);
      border-radius: 4px;
      padding: 2px 7px;
    }}
    a {{ color: var(--accent); text-decoration: none; word-break: break-all; }}
    a:hover {{ text-decoration: underline; }}
    .prov {{
      font-size: 0.82rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
    }}
    code {{
      background: rgba(15, 23, 42, 0.7);
      padding: 1px 5px;
      border-radius: 4px;
      color: var(--text);
    }}
  </style>
</head>
<body>
  <header>
    <h1>eSearcher 2.0 — Discovered Links</h1>
    <div class="meta">Updated: {updated_at}</div>
  </header>

  <section class="summary">
    <div class="pill">Total Links: <strong>{total_links}</strong></div>
    <div class="pill">New: <strong>{new_links}</strong></div>
    <div class="pill">Reviewed: <strong>{reviewed_links}</strong></div>
    <div class="pill">Errors: <strong>{error_items}</strong></div>
  </section>

  <section class="controls">
    <select id="folder-filter" aria-label="Filter by profile folder">
      <option value="__all__">All Profiles</option>
    </select>
    <select id="status-filter" aria-label="Filter by status">
      <option value="__all__">All Statuses</option>
      <option value="new">New</option>
      <option value="reviewed">Reviewed</option>
      <option value="error">Error</option>
    </select>
    <select id="source-filter" aria-label="Filter by source">
      <option value="__all__">All Sources</option>
      <option value="base">base</option>
      <option value="expansion">expansion</option>
    </select>
    <input id="search-input" type="search" placeholder="Filter by URL, query, or profile..." />
  </section>

  <main id="results"></main>

  <script id="esearcher-data" type="application/json">
{embedded_json}
  </script>

  <script>
    (function () {{
      const rawTag = document.getElementById("esearcher-data");
      const store = JSON.parse(rawTag ? rawTag.textContent : "{{}}");
      const folders = store.folders || {{}};

      const folderSelect = document.getElementById("folder-filter");
      const statusSelect = document.getElementById("status-filter");
      const sourceSelect = document.getElementById("source-filter");
      const searchInput = document.getElementById("search-input");
      const resultsEl = document.getElementById("results");

      const folderKeys = Object.keys(folders).sort();
      for (const key of folderKeys) {{
        const opt = document.createElement("option");
        const label = (folders[key] && folders[key].search_name) ? folders[key].search_name : `Profile ${{key}}`;
        opt.value = key;
        opt.textContent = `[${{key}}] ${{label}}`;
        folderSelect.appendChild(opt);
      }}

      function escapeHtml(str) {{
        return String(str || "")
          .replace(/&/g, "&amp;")
          .replace(/</g, "&lt;")
          .replace(/>/g, "&gt;")
          .replace(/"/g, "&quot;");
      }}

      function render() {{
        const fFilter = folderSelect.value;
        const stFilter = statusSelect.value;
        const srcFilter = sourceSelect.value;
        const qFilter = (searchInput.value || "").trim().toLowerCase();

        const rows = [];
        for (const fKey of folderKeys) {{
          if (fFilter !== "__all__" && fKey !== fFilter) continue;
          const fObj = folders[fKey] || {{}};
          const fName = fObj.search_name || `Profile ${{fKey}}`;
          const items = Array.isArray(fObj.items) ? fObj.items : [];

          for (const item of items) {{
            if (!item || typeof item !== "object") continue;
            const status = item.status || "new";
            const src = item.discovery_source || "base";
            if (stFilter !== "__all__" && status !== stFilter) continue;
            if (srcFilter !== "__all__" && src !== srcFilter) continue;

            const url = item.url || "";
            const msg = item.message || "";
            const queryUsed = item.query_used || "";
            const matchedQueries = Array.isArray(item.matched_queries) ? item.matched_queries.join(" | ") : "";
            const haystack = `${{fKey}} ${{fName}} ${{url}} ${{msg}} ${{queryUsed}} ${{matchedQueries}} ${{src}}`.toLowerCase();
            if (qFilter && !haystack.includes(qFilter)) continue;

            rows.push({{ fKey, fName, item, status, src, url, msg, queryUsed }});
          }}
        }}

        if (!rows.length) {{
          resultsEl.innerHTML = '<div class="meta">No matching discovery records.</div>';
          return;
        }}

        resultsEl.innerHTML = rows.map((r) => {{
          const statusClass = `status-${{escapeHtml(r.status)}}`;
          const targetHtml = r.url
            ? `<a href="${{escapeHtml(r.url)}}" target="_blank" rel="noopener noreferrer">${{escapeHtml(r.url)}}</a>`
            : `<span>${{escapeHtml(r.msg || "(status entry)")}}</span>`;
          const hits = Number(r.item.hits || 1);
          const firstSeen = r.item.first_seen || "";
          const lastSeen = r.item.last_seen || "";

          return `
            <article class="record">
              <div class="record-top">
                <span class="badge ${{statusClass}}">${{escapeHtml(r.status)}}</span>
                <span class="source-tag">${{escapeHtml(r.src)}}</span>
                <span class="meta">[${{escapeHtml(r.fKey)}}] ${{escapeHtml(r.fName)}}</span>
              </div>
              <div>${{targetHtml}}</div>
              <div class="prov" style="margin-top:6px;">
                <span>query: <code>${{escapeHtml(r.queryUsed)}}</code></span>
                <span>hits: <strong>${{hits}}</strong></span>
                <span>first: ${{escapeHtml(firstSeen)}}</span>
                <span>last: ${{escapeHtml(lastSeen)}}</span>
              </div>
            </article>
          `;
        }}).join("");
      }}

      folderSelect.addEventListener("change", render);
      statusSelect.addEventListener("change", render);
      sourceSelect.addEventListener("change", render);
      searchInput.addEventListener("input", render);
      render();
    }})();
  </script>
</body>
</html>
"""

    def generate_html(self, store: dict[str, Any]) -> Path:
        """Write standalone HTML report to self.output_path and return the path."""
        try:
            self.output_path.parent.mkdir(parents=True, exist_ok=True)
            content = self.render_html(store)
            self.output_path.write_text(content, encoding="utf-8")
        except OSError as exc:
            logger.error("Failed to write HTML report to %s: %s", self.output_path, exc, exc_info=True)
            raise
        logger.info("Wrote standalone HTML report to %s (%d byte(s)).", self.output_path, len(content))
        return self.output_path
