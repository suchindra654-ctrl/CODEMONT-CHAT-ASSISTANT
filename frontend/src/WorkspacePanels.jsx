import { lazy, Suspense } from 'react'
import {
  Activity, ArrowRight, Check, ChevronDown, ChevronRight, Database, File,
  FileSpreadsheet, FileText, Files, LoaderCircle, Search, ShieldCheck, Table2,
  Upload, X, LayoutDashboard, BarChart3, Trash2,
} from 'lucide-react'

const AssistantChart = lazy(() => import('./ChartPanel'))
const fmt = (value) => Number(value || 0).toLocaleString()

export function MessageMeta({ message }) {
  const meta = message.meta || {}
  const database = meta.database || {}
  const sql = meta.sql || database.sql
  const tables = meta.source_tables || database.source_tables || []
  const citations = meta.citations || []
  return <>
    {meta.chart && <Suspense fallback={<div className="chart-card chart-loading">Preparing chart…</div>}><AssistantChart chart={meta.chart} /></Suspense>}
    {citations.length > 0 && <div className="citation-list"><span className="eyebrow">SOURCES</span>{citations.map((citation, index) => <span className="citation" key={`${citation.document_id}-${index}`}><FileText size={13} />{citation.filename || `Document ${citation.document_id}`}{citation.page_number ? ` · page ${citation.page_number}` : ''}</span>)}</div>}
    {sql && <details className="evidence"><summary><ShieldCheck size={14} /> SQL evidence <ChevronDown size={14} /></summary><div className="evidence-body">{tables.length > 0 && <p>Tables: {tables.join(', ')}</p>}<pre>{sql}</pre></div></details>}
  </>
}

export function DataWorkspace({ schema, integrity, relationships, csvFiles, loading, busyAction, csvInputRef, uploadFiles, removeSourceFile, loadSchema, runIntegrity, discoverRelationships }) {
  const tableCount = schema?.tables?.length ?? 0
  return <div className="workspace-page">
    <div className="page-heading-row"><div><span className="eyebrow">YOUR CONNECTED DATA</span><h1>Data workspace</h1><p>Upload CSV files, inspect their structure, and check table relationships.</p></div><button className="button secondary" onClick={loadSchema} disabled={loading}><Activity size={15} /> Refresh schema</button></div>
    <div className="upload-banner"><div className="upload-banner-icon"><FileSpreadsheet size={23} /></div><div className="upload-banner-copy"><h2>Bring in a dataset</h2><p>Upload CSV files up to 20 MB. They become queryable tables in your workspace.</p></div><input ref={csvInputRef} type="file" accept=".csv,text/csv" multiple hidden onChange={(event) => uploadFiles('csv', event.target.files)} /><button className="button primary" onClick={() => csvInputRef.current?.click()} disabled={busyAction === 'csv'}>{busyAction === 'csv' ? <LoaderCircle className="spin" size={15} /> : <Upload size={15} />} Upload CSV</button></div>
    <div className="metric-row"><div className="metric-card"><span>TABLES</span><strong>{tableCount}</strong><small>Available for analysis</small></div><div className="metric-card"><span>CSV FILES</span><strong>{csvFiles.length}</strong><small>Uploaded datasets</small></div><div className="metric-card"><span>RELATIONSHIPS</span><strong>{relationships?.candidate_count ?? '—'}</strong><small>Discovered table links</small></div></div>
    <div className="panel"><div className="panel-heading"><div><h2>Uploaded tables</h2><p>Tables your assistant can query</p></div><button className="button secondary small" onClick={discoverRelationships} disabled={busyAction === 'relationships'}>{busyAction === 'relationships' ? <LoaderCircle className="spin" size={14} /> : <Activity size={14} />} Discover relationships</button></div>
      {csvFiles.length ? <div className="table-wrap"><table><thead><tr><th>FILE</th><th>TABLE</th><th>ROWS</th><th>COLUMNS</th><th>STATUS</th><th>ORIGINAL FILE</th></tr></thead><tbody>{csvFiles.map((file) => <tr key={file.id}><td><span className="file-cell"><FileSpreadsheet size={15} />{file.filename}</span></td><td><code>{file.table_name}</code></td><td>{fmt(file.rows)}</td><td>{file.columns}</td><td><span className="status-pill"><Check size={12} /> {file.status}</span></td><td>{file.source_available ? <button className="source-remove" type="button" title="Remove original file; keep imported table data" aria-label={`Remove original CSV ${file.filename}`} disabled={busyAction === `remove-csv-${file.id}`} onClick={() => removeSourceFile("csv", file)}>{busyAction === `remove-csv-${file.id}` ? <LoaderCircle className="spin" size={14} /> : <><Trash2 size={13} /> Remove</>}</button> : <span className="source-removed">Removed · data retained</span>}</td></tr>)}</tbody></table></div> : <div className="empty-panel"><FileSpreadsheet size={24} /><b>No CSV datasets uploaded</b><span>Upload a CSV to make it available for SQL questions and analytics.</span></div>}
    </div>
    <div className="panel"><div className="panel-heading"><div><h2>Schema explorer</h2><p>Columns and relationships detected from your data</p></div><button className="button secondary small" onClick={runIntegrity} disabled={busyAction === 'integrity'}>{busyAction === 'integrity' ? <LoaderCircle className="spin" size={14} /> : <ShieldCheck size={14} />} Validate data</button></div>
      {schema?.tables?.length ? <div className="schema-grid">{schema.tables.map((table) => <details className="schema-table" key={table.database_table_name} open><summary><Database size={15} /><b>{table.table_name}</b><span>{table.columns.length} fields</span><ChevronDown size={14} /></summary><div className="schema-columns">{table.columns.map((column) => <div className="schema-column" key={column.name}><span><Table2 size={13} />{column.name}</span><code>{column.type}</code>{table.primary_keys?.includes(column.name) && <small>KEY</small>}</div>)}</div></details>)}</div> : <div className="empty-panel compact">{loading ? <LoaderCircle className="spin" /> : <><Database size={22} /><span>Upload a CSV to inspect its schema.</span></>}</div>}
      {relationships?.relationships && <div className="relationship-results"><h3>Relationship candidates <span>{relationships.candidate_count}</span></h3>{relationships.relationships.slice(0, 12).map((item, index) => <div className="relationship-row" key={`${item.first_table}-${item.second_table}-${index}`}><span>{item.first_table}.{item.first_column}</span><ArrowRight size={14} /><span>{item.second_table}.{item.second_column}</span><small>{Math.round((item.confidence || 0) * 100)}% confidence</small></div>)}</div>}
      {integrity && <details className="result-details" open><summary>Data validation result</summary><pre>{JSON.stringify(integrity, null, 2)}</pre></details>}
    </div>
  </div>
}

export function DocumentsWorkspace({ documents, activeDocument, setActiveDocument, loadDocument, docInputRef, uploadFiles, removeSourceFile, busyAction, openDocumentChat }) {
  return <div className="workspace-page">
    <div className="page-heading-row"><div><span className="eyebrow">DOCUMENT INTELLIGENCE</span><h1>Documents</h1><p>Upload reference files, then ask grounded questions with citations.</p></div><input ref={docInputRef} type="file" accept=".pdf,.docx,.txt,application/pdf,text/plain" multiple hidden onChange={(event) => uploadFiles('documents', event.target.files)} /><button className="button primary" onClick={() => docInputRef.current?.click()} disabled={busyAction === 'documents'}>{busyAction === 'documents' ? <LoaderCircle className="spin" size={15} /> : <Upload size={15} />} Upload documents</button></div>
    <div className="doc-info-strip"><div className="doc-type-icon"><FileText size={19} /></div><div><b>PDF, DOCX and TXT</b><span>Up to 20 MB per file · processed into searchable passages</span></div><button className="text-button" onClick={() => openDocumentChat('')}>Ask your documents <ArrowRight size={14} /></button></div>
    <div className="panel"><div className="panel-heading"><div><h2>Document library</h2><p>{documents.length} uploaded {documents.length === 1 ? 'document' : 'documents'}</p></div><span className="library-count"><Files size={15} /> {documents.length}</span></div>
      {documents.length ? <div className="document-list">{documents.map((doc) => <div className={`document-row ${activeDocument?.id === doc.id ? 'chosen' : ''}`} key={doc.id}><button className="document-open" type="button" onClick={() => loadDocument(doc.id)}><span className={`doc-file-icon ${doc.file_type}`}>{doc.file_type === 'pdf' ? <FileText size={18} /> : doc.file_type === 'docx' ? <File size={18} /> : <FileText size={18} />}</span><span className="document-main"><b>{doc.filename}</b><span>{doc.file_type?.toUpperCase()} · {(doc.file_size / 1024).toFixed(0)} KB{doc.document_date ? ` · ${doc.document_date.slice(0, 10)}` : ''}</span></span><span className={`doc-status ${doc.status}`}>{doc.status}</span><ChevronRight size={16} /></button>{doc.source_available ? <button className="source-remove" type="button" title="Remove original file; keep indexed content" aria-label={`Remove original document ${doc.filename}`} disabled={busyAction === `remove-documents-${doc.id}`} onClick={() => removeSourceFile("documents", doc)}>{busyAction === `remove-documents-${doc.id}` ? <LoaderCircle className="spin" size={14} /> : <><Trash2 size={13} /> Remove file</>}</button> : <span className="source-removed">Original removed · content retained</span>}</div>)}</div> : <div className="empty-panel"><Files size={24} /><b>Your library is ready</b><span>Add PDF, Word, or text documents to ask questions with source citations.</span><button className="button secondary small" onClick={() => docInputRef.current?.click()}><Upload size={14} /> Upload a document</button></div>}
    </div>
    {activeDocument && <div className="panel detail-panel"><div className="panel-heading"><div><h2>{activeDocument.filename}</h2><p>Document details</p></div><button className="icon-btn muted" onClick={() => setActiveDocument(null)} aria-label="Close details"><X size={17} /></button></div><div className="detail-grid"><span>Type</span><b>{activeDocument.file_type?.toUpperCase()}</b><span>Status</span><b>{activeDocument.status}</b><span>Version</span><b>{activeDocument.version || '—'}</b><span>Chunks indexed</span><b>{activeDocument.chunk_count ?? '—'}</b><span>Original file</span><b>{activeDocument.source_available === false ? 'Removed · content retained' : 'Available'}</b><span>Document date</span><b>{activeDocument.document_date?.slice(0, 10) || '—'}</b></div><button className="button primary detail-action" onClick={() => openDocumentChat(String(activeDocument.id))}>Ask about this document <ArrowRight size={15} /></button></div>}
  </div>
}

const ACTIONS = [
  { id: 'revenue', title: 'Store revenue', description: 'Highest revenue store for a year', icon: BarChart3 },
  { id: 'customers', title: 'Top customers', description: 'Top customers at a selected store', icon: Activity },
  { id: 'returns', title: 'Return analysis', description: 'Most returned products and reasons', icon: Files },
  { id: 'refunds', title: 'Refunds by region', description: 'Compare refund amounts by region', icon: LayoutDashboard },
  { id: 'segment', title: 'Customer segment', description: 'Bengaluru platinum laptop buyers', icon: Search },
]

export function AnalyticsWorkspace({ analytics, busyAction, runAnalytics, year, setYear, storeId, setStoreId }) {
  return <div className="workspace-page">
    <div className="page-heading-row"><div><span className="eyebrow">PREBUILT BUSINESS QUERIES</span><h1>Analytics</h1><p>Run the backend’s verified business reports against uploaded datasets.</p></div><div className="verified-mark"><ShieldCheck size={15} /> Read-only queries</div></div>
    <div className="analytics-grid">{ACTIONS.map(({ id, title, description, icon: Icon }) => <article className="analytic-card" key={id}><div className="analytic-top"><span className="analytic-icon"><Icon size={17} /></span><span className="verified-dot"><Check size={11} /></span></div><h2>{title}</h2><p>{description}</p>{id === 'revenue' && <label className="field-label">YEAR<input type="number" min="2000" max="2100" value={year} onChange={(event) => setYear(event.target.value)} /></label>}{id === 'customers' && <label className="field-label">STORE ID<input value={storeId} onChange={(event) => setStoreId(event.target.value)} placeholder="e.g. S04" /></label>}<button className="button secondary full" disabled={busyAction === id || (id === 'customers' && !storeId.trim())} onClick={() => {
        const routes = { revenue: `/analytics/store-revenue?year=${encodeURIComponent(year)}`, customers: `/analytics/top-customers?store_id=${encodeURIComponent(storeId)}&year=${encodeURIComponent(year)}&limit=3`, returns: '/analytics/returns', refunds: '/analytics/refunds-by-region', segment: '/analytics/bengaluru-platinum-laptop-buyers' }
        runAnalytics(id, routes[id])
      }}>{busyAction === id ? <LoaderCircle className="spin" size={14} /> : <ArrowRight size={14} />} Run report</button>{analytics[id] && <div className="analytic-result"><pre>{JSON.stringify(analytics[id], null, 2)}</pre></div>}</article>)}</div>
    <div className="analytics-note"><ShieldCheck size={16} /><span>Reports use the backend’s fixed SQL and calculated business rules. For custom questions and charts, use Assistant in Data mode or Everything mode.</span></div>
  </div>
}
