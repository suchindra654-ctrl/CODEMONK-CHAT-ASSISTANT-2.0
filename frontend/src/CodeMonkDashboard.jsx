import { useEffect, useMemo, useState } from "react";
import {
  Activity, ArrowDown, ArrowRight, Braces, Check, ChevronDown, CircleDot,
  Database, FileSpreadsheet, GitBranch, Layers3, Network, ScanSearch,
  Search, ShieldCheck, Sparkles, Upload, Workflow,
} from "lucide-react";
import { getSchema } from "./services/api";

const demoSchema = {
  database: "SQLite · sample workspace",
  tables: [
    { name: "customers", row_count: 140, columns: ["customer_id", "full_name", "home_city", "signup_date", "loyalty_tier"] },
    { name: "orders", row_count: 900, columns: ["order_id", "customer_id", "store_id", "order_date", "channel", "payment_method", "order_status"] },
    { name: "stores", row_count: 8, columns: ["store_id", "store_name", "city", "region", "opened_date", "store_manager"] },
    { name: "order_items", row_count: 1329, columns: ["order_item_id", "order_id", "product_id", "quantity", "unit_price_inr", "discount_pct"] },
    { name: "products", row_count: 22, columns: ["product_id", "product_name", "category", "brand", "list_price_inr", "launch_date"] },
    { name: "returns", row_count: 64, columns: ["return_id", "order_item_id", "return_date", "return_reason", "refund_amount_inr"] },
  ],
  relationships: [
    { from: "customers", to: "orders", key: "customer_id" },
    { from: "orders", to: "stores", key: "store_id" },
    { from: "orders", to: "order_items", key: "order_id" },
    { from: "order_items", to: "products", key: "product_id" },
    { from: "order_items", to: "returns", key: "order_item_id" },
  ],
};

const coords = {
  customers: [116, 74], orders: [360, 74], stores: [604, 74],
  returns: [116, 220], order_items: [360, 220], products: [604, 220],
};

const architecture = [
  { icon: Layers3, name: "Frontend", detail: "Chat · uploads · schema · SQL · results", tint: "violet" },
  { icon: Workflow, name: "FastAPI", detail: "Routes · validation · sessions", tint: "blue" },
  { icon: GitBranch, name: "LangGraph", detail: "Discover · select · query · explain", tint: "cyan" },
  { icon: Sparkles, name: "Gemini", detail: "Reasoning · structured output · tools", tint: "amber" },
  { icon: ScanSearch, name: "Data intelligence", detail: "SQLAlchemy · SQLGlot · Pandas · NetworkX", tint: "green" },
  { icon: Database, name: "SQL database", detail: "SQLite now · MySQL · PostgreSQL ready", tint: "slate" },
];

function shortNumber(value) {
  return new Intl.NumberFormat("en", { notation: value > 9999 ? "compact" : "standard" }).format(value || 0);
}

export default function CodeMonkDashboard({ onAsk, onUpload }) {
  const [schema, setSchema] = useState(demoSchema);
  const [live, setLive] = useState(false);
  const [selected, setSelected] = useState("orders");

  useEffect(() => {
    let mounted = true;
    getSchema().then((data) => {
      if (mounted && data?.tables?.length) { setSchema(data); setLive(true); }
    }).catch(() => {});
    return () => { mounted = false; };
  }, []);

  const stats = useMemo(() => schema.stats || {
    table_count: schema.tables.length,
    column_count: schema.tables.reduce((sum, table) => sum + table.columns.length, 0),
    relationship_count: schema.relationships.length,
    row_count: schema.tables.reduce((sum, table) => sum + table.row_count, 0),
  }, [schema]);
  const activeTable = schema.tables.find((table) => table.name === selected) || schema.tables[0];

  return (
    <div className="cm-dashboard">
      <div className="cm-hero">
        <div className="cm-hero-copy">
          <div className="cm-eyebrow"><span className="cm-eyebrow-dot" /> UNIVERSAL DATABASE INTELLIGENCE</div>
          <h1>Ask your data.<br /><span>Understand the whole picture.</span></h1>
          <p>Explore connected tables, generate validated SQL, and get clear answers from your database in one conversation.</p>
          <div className="cm-hero-actions">
            <button className="cm-primary" onClick={() => onAsk("Which store had the highest revenue in 2025?")}><Sparkles size={16} /> Try a sample question <ArrowRight size={15} /></button>
            <button className="cm-secondary" onClick={onUpload}><Upload size={16} /> Add a dataset</button>
          </div>
          <div className="cm-safety"><ShieldCheck size={15} /> Read-only queries · schema-aware joins · SQL validation</div>
        </div>
        <div className="cm-hero-visual" aria-hidden="true">
          <div className="cm-orbit cm-orbit-a" /><div className="cm-orbit cm-orbit-b" />
          <div className="cm-orbit-core"><Network size={30} /></div>
          <div className="cm-float cm-float-top"><span className="cm-mini-dot" /> Schema mapped</div>
          <div className="cm-float cm-float-bottom"><Braces size={15} /> SELECT · JOIN · EXPLAIN</div>
          <div className="cm-node cm-node-one"><Database size={15} /></div><div className="cm-node cm-node-two"><GitBranch size={15} /></div><div className="cm-node cm-node-three"><Sparkles size={15} /></div>
        </div>
      </div>

      <div className="cm-stat-row">
        {[
          ["DATA TABLES", stats.table_count, "database tables"],
          ["COLUMNS MAPPED", stats.column_count, "fields discovered"],
          ["RELATIONSHIPS", stats.relationship_count, "join paths found"],
          ["ROWS AVAILABLE", shortNumber(stats.row_count), "ready to explore"],
        ].map(([label, value, hint]) => <div className="cm-stat" key={label}><span>{label}</span><strong>{value}</strong><small>{hint}</small></div>)}
      </div>

      <section className="cm-section">
        <div className="cm-section-heading"><div><div className="cm-kicker">YOUR DATA, CONNECTED</div><h2>Schema intelligence</h2></div><span className={`cm-live ${live ? "is-live" : "is-preview"}`}><span />{live ? "LIVE DATABASE" : "SAMPLE PREVIEW"}</span></div>
        <div className="cm-schema-layout">
          <div className="cm-graph-card">
            <div className="cm-card-top"><div><strong>Relationship map</strong><small>{schema.database}</small></div><button className="cm-icon-button" title="Schema graph"><Network size={16} /></button></div>
            <div className="cm-graph-wrap">
              <svg className="cm-edges" viewBox="0 0 720 294" role="img" aria-label="Database table relationships">
                {schema.relationships.map((edge, index) => {
                  const a = coords[edge.from], b = coords[edge.to];
                  if (!a || !b) return null;
                  const x1 = a[0] + 88, y1 = a[1] + 28, x2 = b[0] + 88, y2 = b[1] + 28;
                  return <g key={`${edge.from}-${edge.to}-${index}`}><line x1={x1} y1={y1} x2={x2} y2={y2} /><circle cx={(x1+x2)/2} cy={(y1+y2)/2} r="3" /></g>;
                })}
              </svg>
              {schema.tables.map((table) => {
                const [x, y] = coords[table.name] || [24, 24];
                return <button key={table.name} onClick={() => setSelected(table.name)} className={`cm-table-node ${selected === table.name ? "is-selected" : ""}`} style={{ left: `${(x / 720) * 100}%`, top: `${(y / 294) * 100}%` }}>
                  <span className="cm-node-head"><Database size={13} /> {table.name}</span><small>{shortNumber(table.row_count)} rows <i /> {table.columns.length} cols</small>
                </button>;
              })}
            </div>
            <div className="cm-graph-legend"><span><span className="cm-legend-line" /> shared key relationship</span><span><CircleDot size={13} /> select a table to inspect</span></div>
          </div>
          <div className="cm-detail-card">
            <div className="cm-card-top"><div><strong>{activeTable?.name || "Table details"}</strong><small>{shortNumber(activeTable?.row_count)} rows · {activeTable?.columns.length} columns</small></div><ChevronDown size={17} /></div>
            <div className="cm-column-list">{(activeTable?.columns || []).map((column) => {
              const name = typeof column === "string" ? column : column.name;
              const pk = typeof column === "object" && column.primary_key;
              return <div className="cm-column" key={name}><span className={pk || name.endsWith("_id") ? "cm-key-icon" : "cm-field-icon"}>{pk || name.endsWith("_id") ? <GitBranch size={12} /> : <Braces size={12} />}</span><span>{name}</span><small>{pk ? "PRIMARY KEY" : name.endsWith("_id") ? "KEY" : "FIELD"}</small></div>;
            })}</div>
            <div className="cm-detail-foot"><Check size={14} /> Schema discovered automatically</div>
          </div>
        </div>
      </section>

      <section className="cm-section cm-architecture-section">
        <div className="cm-section-heading"><div><div className="cm-kicker">SYSTEM BLUEPRINT</div><h2>Built for database questions</h2></div><span className="cm-blueprint-label"><Activity size={14} /> CODEMONK 2.0</span></div>
        <div className="cm-architecture">
          {architecture.map((layer, index) => <div className={`cm-layer cm-${layer.tint}`} key={layer.name}><div className="cm-layer-icon"><layer.icon size={17} /></div><div className="cm-layer-text"><strong>{layer.name}</strong><small>{layer.detail}</small></div>{index < architecture.length - 1 && <ArrowDown className="cm-layer-arrow" size={15} />}</div>)}
        </div>
        <div className="cm-workflow-strip"><span>DATASET INGESTION</span><ArrowRight size={13} /><span>SCHEMA DISCOVERY</span><ArrowRight size={13} /><span>RELATIONSHIP DETECTION</span><ArrowRight size={13} /><span>QUESTION UNDERSTANDING</span><ArrowRight size={13} /><span>TABLE SELECTION</span><ArrowRight size={13} /><span>SQL GENERATION</span><ArrowRight size={13} /><span>VALIDATION &amp; EXECUTION</span><ArrowRight size={13} /><span>ANSWER</span></div>
      </section>

      <section className="cm-suggestions">
        <div><div className="cm-kicker">START WITH A QUESTION</div><h2>What would you like to know?</h2><p>Try one of the sample questions from the VoltKart dataset.</p></div>
        <div className="cm-question-grid">{["Which store had the highest revenue in 2025?", "Which products had the most returns?", "Show monthly order trends by channel."].map((question) => <button key={question} onClick={() => onAsk(question)}><Search size={15} />{question}<ArrowRight size={14} /></button>)}</div>
      </section>
      <div className="cm-footer"><span><FileSpreadsheet size={14} /> VoltKart sample workspace</span><span><span className="cm-footer-dot" /> {live ? "Connected to local SQLite" : "Connect API for live schema"}</span></div>
    </div>
  );
}
