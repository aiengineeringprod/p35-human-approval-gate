import { useEffect, useState } from "react";
import type { ApiOperation } from "./types";

/** Lists every operation from the live spec and embeds Swagger UI served by the API at /docs. */
export default function ApiExplorer() {
  const [operations, setOperations] = useState<ApiOperation[]>([]);
  const [swagger, setSwagger] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    fetch("/openapi.json")
      .then((response) => response.json())
      .then((schema: { paths: Record<string, Record<string, { summary?: string }>> }) => {
        const rows: ApiOperation[] = [];
        for (const [path, methods] of Object.entries(schema.paths)) {
          for (const [method, operation] of Object.entries(methods)) {
            rows.push({ path, method: method.toUpperCase(), summary: operation.summary ?? "" });
          }
        }
        setOperations(rows);
      })
      .catch(() => setError("The live OpenAPI document could not be loaded. Is the API running?"));
  }, []);
  return (
    <section className="fade-in knowledge">
      <div className="section-heading"><span className="eyebrow">KNOWLEDGE BASE</span>
        <h1>API Explorer</h1>
        <p>Every operation from the live spec. Use Swagger for the request and response examples.</p></div>
      {error && <p className="error" role="alert">{error}</p>}
      <p className="muted">{operations.length} operations listed from /openapi.json</p>
      <ul className="api-list">{operations.map((op) => (
        <li key={`${op.method} ${op.path}`}><span className={`method method-${op.method.toLowerCase()}`}>{op.method}</span>
          <code>{op.path}</code><span>{op.summary}</span></li>
      ))}</ul>
      <button className="secondary" onClick={() => setSwagger(!swagger)}>{swagger ? "Hide Swagger UI" : "Open Swagger UI"}</button>
      {swagger && <iframe className="swagger" title="Swagger UI" src="/docs" />}
    </section>
  );
}
