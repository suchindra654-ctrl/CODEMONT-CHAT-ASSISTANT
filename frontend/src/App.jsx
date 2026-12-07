import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Activity, ArrowDownToLine, ArrowRight, BarChart3, BookOpen, Check,
  ChevronRight, CircleHelp, Database, Files, LayoutDashboard, LoaderCircle,
  MessageCircle, MessageSquarePlus, MoreHorizontal, Pencil, Plus, Search, Send,
  ShieldCheck, Sparkles, Table2, Trash2, X, Zap,
} from 'lucide-react'
import { get, post, remove, request } from './api'
import { AnalyticsWorkspace, DataWorkspace, DocumentsWorkspace, MessageMeta } from './WorkspacePanels'
import './App.css'

const NAV = [
  { id: 'chat', label: 'Assistant', icon: MessageCircle },
  { id: 'data', label: 'Data workspace', icon: Database },
  { id: 'documents', label: 'Documents', icon: Files },
  { id: 'analytics', label: 'Analytics', icon: BarChart3 },
]

const errorText = (error) => error?.message || 'Something went wrong. Please try again.'
const formatDate = (value) => {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })
}
const readMetadata = (value) => {
  if (!value) return {}
  try { return JSON.parse(value) || {} } catch { return {} }
}
const normalizeMessage = (message) => ({
  id: message.id,
  role: message.role,
  content: message.content,
  createdAt: message.created_at,
  meta: readMetadata(message.metadata_json),
})

function App() {
  const [section, setSection] = useState('chat')
  const [conversations, setConversations] = useState([])
  const [activeId, setActiveId] = useState(null)
  const [messages, setMessages] = useState([])
  const [draft, setDraft] = useState('')
  const [mode, setMode] = useState('unified')
  const [selectedDocument, setSelectedDocument] = useState('')
  const [documents, setDocuments] = useState([])
  const [csvFiles, setCsvFiles] = useState([])
  const [schema, setSchema] = useState(null)
  const [integrity, setIntegrity] = useState(null)
  const [relationships, setRelationships] = useState(null)
  const [analytics, setAnalytics] = useState({})
  const [year, setYear] = useState('2025')
  const [storeId, setStoreId] = useState('')
  const [loading, setLoading] = useState(false)
  const [sending, setSending] = useState(false)
  const [busyAction, setBusyAction] = useState('')
  const [toast, setToast] = useState('')
  const [apiStatus, setApiStatus] = useState('checking')
  const [searchText, setSearchText] = useState('')
  const [renamingId, setRenamingId] = useState(null)
  const [renameDraft, setRenameDraft] = useState('')
  const [activeDocument, setActiveDocument] = useState(null)
  const [mobileSidebar, setMobileSidebar] = useState(false)
  const endRef = useRef(null)
  const textareaRef = useRef(null)
  const csvInputRef = useRef(null)
  const docInputRef = useRef(null)

  const refreshConversations = useCallback(async () => {
    const data = await get('/conversations/')
    setConversations(data.conversations || [])
    return data.conversations || []
  }, [])
  const refreshDocuments = useCallback(async () => {
    const [docs, tables] = await Promise.all([get('/documents/'), get('/upload/files')])
    setDocuments(Array.isArray(docs) ? docs : [])
    setCsvFiles(Array.isArray(tables) ? tables : [])
  }, [])

  useEffect(() => {
    let live = true
    Promise.allSettled([get('/health'), refreshConversations(), refreshDocuments()]).then((results) => {
      if (live) setApiStatus(results[0].status === 'fulfilled' ? 'online' : 'offline')
    })
    return () => { live = false }
  }, [refreshConversations, refreshDocuments])
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages, sending])
  useEffect(() => { setMobileSidebar(false) }, [section])
  useEffect(() => {
    if (section !== 'data') return
    setLoading(true)
    get('/schema/').then(setSchema).catch((error) => setToast(errorText(error))).finally(() => setLoading(false))
  }, [section])

  const activeConversation = useMemo(() => conversations.find((item) => item.id === activeId), [conversations, activeId])
  const filteredConversations = useMemo(() => conversations.filter((item) => item.title?.toLowerCase().includes(searchText.toLowerCase())), [conversations, searchText])

  async function openConversation(id) {
    setActiveId(id)
    setLoading(true)
    try {
      const data = await get(`/conversations/${id}`)
      setMessages((data.messages || []).map(normalizeMessage))
      setSection('chat')
    } catch (error) { setToast(errorText(error)) }
    finally { setLoading(false) }
  }

  async function startConversation() {
    try {
      const data = await post('/conversations/', { title: 'New conversation' })
      setConversations((items) => [data.conversation, ...items])
      setActiveId(data.conversation.id)
      setMessages([])
      setSection('chat')
      requestAnimationFrame(() => textareaRef.current?.focus())
    } catch (error) { setToast(errorText(error)) }
  }

  function beginRename(item) {
    setRenamingId(item.id)
    setRenameDraft(item.title || 'New conversation')
  }

  function cancelRename() {
    setRenamingId(null)
    setRenameDraft('')
  }

  async function saveConversationTitle(event, item) {
    event.preventDefault()
    const title = renameDraft.trim()
    if (!title) {
      setToast('Enter a name for this conversation')
      return
    }

    const action = `rename-${item.id}`
    setBusyAction(action)
    try {
      const result = await request(`/conversations/${item.id}`, {
        method: 'PATCH',
        body: { title },
      })
      const updated = result.conversation
      setConversations((items) => [updated, ...items.filter((conversation) => conversation.id !== item.id)])
      setRenamingId(null)
      setRenameDraft('')
      setToast('Conversation renamed')
    } catch (error) {
      setToast(errorText(error))
    } finally {
      setBusyAction('')
    }
  }

  async function persistMessage(conversationId, role, content, meta = {}) {
    await post(`/conversations/${conversationId}/messages`, {
      role,
      content,
      metadata_json: Object.keys(meta).length ? JSON.stringify(meta) : null,
    })
  }

  async function sendMessage(value = draft) {
    const question = value.trim()
    if (question.length < 3 || sending) return
    setSending(true)
    setDraft('')
    let conversationId = activeId
    const localUser = { id: `local-${Date.now()}`, role: 'user', content: question, createdAt: new Date().toISOString(), meta: {} }
    setMessages((items) => [...items, localUser])
    try {
      if (!conversationId) {
        const created = await post('/conversations/', { title: question.slice(0, 60) })
        conversationId = created.conversation.id
        setActiveId(conversationId)
        setConversations((items) => [created.conversation, ...items])
      }
      let answer
      let meta = {}
      if (mode === 'unified') {
        const result = await post(`/chat/${conversationId}/ask`, { question })
        answer = result.answer
        meta = { chart: result.chart, citations: result.sources?.documents?.citations || [], database: result.sources?.database || {} }
      } else if (mode === 'data') {
        const result = await post('/query/ask', { question })
        answer = result.answerable === false ? (result.reason || 'This question cannot be answered from the available tables.') : result.answer
        meta = result.evidence || {}
        if (result.evidence?.sql) meta.sql = result.evidence.sql
      } else {
        const result = await post('/documents/ask', { question, document_id: selectedDocument ? Number(selectedDocument) : null })
        answer = result.answer
        meta = { citations: result.citations || result.sources || [] }
      }
      const assistant = { id: `answer-${Date.now()}`, role: 'assistant', content: answer || 'The backend returned an empty answer.', createdAt: new Date().toISOString(), meta }
      setMessages((items) => [...items, assistant])
      if (mode !== 'unified') {
        await persistMessage(conversationId, 'user', question)
        await persistMessage(conversationId, 'assistant', assistant.content, meta)
      }
      refreshConversations().catch(() => {})
    } catch (error) {
      setMessages((items) => [...items, { id: `error-${Date.now()}`, role: 'assistant', content: `I couldn't complete that request. ${errorText(error)}`, createdAt: new Date().toISOString(), meta: { error: true } }])
    } finally { setSending(false) }
  }

  async function deleteConversation(item) {
    if (!window.confirm(`Delete “${item.title || 'this conversation'}”? This removes its saved messages.`)) return
    try {
      await remove(`/conversations/${item.id}`)
      setConversations((items) => items.filter((conversation) => conversation.id !== item.id))
      if (activeId === item.id) { setActiveId(null); setMessages([]) }
      setToast('Conversation deleted')
    } catch (error) { setToast(errorText(error)) }
  }

  async function exportConversation() {
    if (!activeId) return
    setBusyAction('export')
    try {
      const result = await request(`/conversations/${activeId}/export`)
      const url = URL.createObjectURL(result.blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `conversation_${activeId}.pdf`
      document.body.appendChild(link)
      link.click()
      link.remove()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (error) { setToast(errorText(error)) }
    finally { setBusyAction('') }
  }

  async function uploadFiles(kind, files) {
    if (!files?.length) return
    const form = new FormData()
    Array.from(files).forEach((file) => form.append('files', file))
    setBusyAction(kind)
    try {
      const result = await request(kind === 'csv' ? '/upload/csv' : '/documents/upload', { method: 'POST', body: form })
      const rows = result.results || []
      const succeeded = rows.filter((item) => item.status === 'completed').length
      const failures = rows.length - succeeded
      setToast(`${succeeded} of ${rows.length} file${rows.length === 1 ? '' : 's'} processed${failures ? ` · ${failures} failed` : ''}`)
      await refreshDocuments()
      if (kind === 'csv') get('/schema/').then(setSchema).catch(() => {})
    } catch (error) { setToast(errorText(error)) }
    finally {
      setBusyAction('')
      if (csvInputRef.current) csvInputRef.current.value = ''
      if (docInputRef.current) docInputRef.current.value = ''
    }
  }

  async function removeSourceFile(kind, item) {
    const name = item.filename || 'this file'
    const removedContent = kind === 'csv'
      ? 'Its database table and uploaded file will also be deleted.'
      : 'Its indexed passages and uploaded file will also be deleted.'
    if (!window.confirm(`Permanently remove “${name}” from this workspace? ${removedContent}`)) return

    const action = `remove-${kind}-${item.id}`
    setBusyAction(action)
    try {
      const path = kind === 'csv'
        ? `/upload/files/${item.id}`
        : `/documents/${item.id}`
      await remove(path)
      await refreshDocuments()
      if (kind === 'csv') {
        setSchema(await get('/schema/'))
        setRelationships(null)
      }
      if (kind === 'documents' && activeDocument?.id === item.id) {
        setActiveDocument(null)
      }
      if (kind === 'documents' && selectedDocument === String(item.id)) {
        setSelectedDocument('')
      }
      setToast(`${kind === 'csv' ? 'Dataset' : 'Document'} and its stored content removed`)
    } catch (error) { setToast(errorText(error)) }
    finally { setBusyAction('') }
  }

  async function loadDocument(id) {
    try { setActiveDocument(await get(`/documents/${id}`)) }
    catch (error) { setToast(errorText(error)) }
  }

  async function loadSchema() {
    setLoading(true)
    try { setSchema(await get('/schema/')) } catch (error) { setToast(errorText(error)) }
    finally { setLoading(false) }
  }
  async function runIntegrity() {
    setBusyAction('integrity')
    try { setIntegrity(await get('/schema/validate')) } catch (error) { setToast(errorText(error)) }
    finally { setBusyAction('') }
  }
  async function discoverRelationships() {
    setBusyAction('relationships')
    try { setRelationships(await get('/schema/discover-relationships')) } catch (error) { setToast(errorText(error)) }
    finally { setBusyAction('') }
  }
  async function runAnalytics(key, path) {
    setBusyAction(key)
    try {
      const result = await get(path)
      setAnalytics((value) => ({ ...value, [key]: result }))
    } catch (error) { setAnalytics((value) => ({ ...value, [key]: { error: errorText(error) } })) }
    finally { setBusyAction('') }
  }

  function openDocumentChat(documentId) {
    setMode('documents')
    setSelectedDocument(documentId)
    setSection('chat')
    setActiveId(null)
    setMessages([])
    requestAnimationFrame(() => textareaRef.current?.focus())
  }
  function setPrompt(prompt) {
    setDraft(prompt)
    setSection('chat')
    requestAnimationFrame(() => textareaRef.current?.focus())
  }

  const pageTitle = NAV.find((item) => item.id === section)?.label || 'Assistant'
  return <div className="app-shell">
    {mobileSidebar && <button className="mobile-scrim" aria-label="Close menu" onClick={() => setMobileSidebar(false)} />}
    <aside className={`sidebar ${mobileSidebar ? 'sidebar-open' : ''}`}>
      <div className="brand"><div className="brand-mark">C</div><div><strong>CODEMONK</strong><span>DATA ASSISTANT</span></div><button className="icon-btn sidebar-close" onClick={() => setMobileSidebar(false)} aria-label="Close navigation"><X size={17} /></button></div>
      <button className="new-chat" onClick={startConversation}><MessageSquarePlus size={17} /> New conversation <span>⌘ K</span></button>
      <div className="nav-label workspace-label">WORKSPACE</div>
      <nav className="main-nav">{NAV.map(({ id, label, icon: Icon }) => <button key={id} className={section === id ? 'nav-item active' : 'nav-item'} onClick={() => setSection(id)}><Icon size={17} strokeWidth={1.8} />{label}{id === 'data' && csvFiles.length > 0 && <small>{csvFiles.length}</small>}</button>)}</nav>
      <div className="conversation-head"><span className="nav-label">RECENT CHATS</span><button className="icon-btn tiny" onClick={() => refreshConversations().catch((error) => setToast(errorText(error)))} aria-label="Refresh conversations"><Activity size={14} /></button></div>
      <label className="conversation-search"><Search size={14} /><input aria-label="Search conversations" placeholder="Find a chat" value={searchText} onChange={(event) => setSearchText(event.target.value)} /></label>
      <div className="conversation-list">{filteredConversations.slice(0, 12).map((item) => <div className={`conversation-row ${item.id === activeId ? 'selected' : ''}`} key={item.id}>{renamingId === item.id ? <form className="conversation-rename" onSubmit={(event) => saveConversationTitle(event, item)}><input autoFocus aria-label={`Name for ${item.title || 'conversation'}`} value={renameDraft} maxLength={255} onChange={(event) => setRenameDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Escape') cancelRename() }} /><button className="icon-btn tiny rename-save" type="submit" title="Save name" aria-label="Save conversation name" disabled={busyAction === `rename-${item.id}`}><Check size={14} /></button><button className="icon-btn tiny rename-cancel" type="button" onClick={cancelRename} title="Cancel rename" aria-label="Cancel rename"><X size={14} /></button></form> : <><button className="conversation-link" onClick={() => openConversation(item.id)} title={item.title}><MessageCircle size={14} /><span>{item.title || 'New conversation'}</span></button><button className="icon-btn tiny rename-chat" onClick={() => beginRename(item)} aria-label={`Rename ${item.title || 'conversation'}`} title="Rename conversation"><Pencil size={13} /></button><button className="icon-btn tiny delete-chat" onClick={() => deleteConversation(item)} aria-label={`Delete ${item.title || 'conversation'}`}><Trash2 size={13} /></button></>}</div>)}{filteredConversations.length === 0 && <p className="empty-side">No conversations yet</p>}</div>
      <div className="sidebar-bottom"><div className={`connection ${apiStatus}`}><span className="status-dot" /><span>{apiStatus === 'online' ? 'Backend connected' : apiStatus === 'offline' ? 'Backend unavailable' : 'Checking connection'}</span></div><div className="profile"><div className="avatar">CM</div><div><b>Workspace</b><span>Local assistant</span></div><MoreHorizontal size={18} /></div></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="topbar-left"><button className="icon-btn mobile-menu" onClick={() => setMobileSidebar(true)} aria-label="Open navigation"><LayoutDashboard size={19} /></button><div className="crumb"><span>Workspace</span><ChevronRight size={14} /><b>{pageTitle}</b></div></div><div className="topbar-actions"><span className="privacy-label" title="Uploaded files stay on configured storage. Questions, schema, and retrieved passages are sent to Google Gemini for generated answers."><ShieldCheck size={14} /> Local files · Gemini API</span><button className="help-button" onClick={() => setToast('Ask questions about your CSV data and uploaded documents. Say “create a bar chart…” to visualize results.')}><CircleHelp size={16} /><span>Help</span></button></div></header>
      <div className="page-content">
        {section === 'chat' && <>
          <div className="chat-toolbar"><div className="chat-title"><div className="section-icon green"><Sparkles size={19} /></div><div><h1>{activeConversation?.title || 'Your data, in conversation'}</h1><p>Ask about your business data and documents</p></div></div><div className="toolbar-actions">{activeId && <button className="button secondary" onClick={exportConversation} disabled={busyAction === 'export'}>{busyAction === 'export' ? <LoaderCircle className="spin" size={15} /> : <ArrowDownToLine size={15} />} Export PDF</button>}<button className="button primary" onClick={startConversation}><Plus size={16} /> New chat</button></div></div>
          <section className="chat-workspace"><div className="messages-area">
            {loading ? <div className="center-state"><LoaderCircle className="spin" /> Loading conversation…</div> : messages.length === 0 ? <div className="welcome-state"><div className="welcome-orb"><Sparkles size={25} /></div><div className="eyebrow">CODEMONK INTELLIGENCE</div><h2>Make sense of your data.</h2><p>Ask across your uploaded tables and documents, or choose a focused mode below.</p><div className="prompt-grid">{[
              { icon: BarChart3, title: 'Compare revenue by store', text: 'Create a bar chart of delivered revenue by store for 2025.' },
              { icon: BookOpen, title: 'Ask your documents', text: 'What does the return policy say about damaged items?' },
              { icon: Table2, title: 'Explore customer data', text: 'Which customers have the highest order totals?' },
            ].map(({ icon: Icon, title, text }) => <button className="prompt-card" key={title} onClick={() => setPrompt(text)}><span className="prompt-icon"><Icon size={16} /></span><b>{title}</b><span>{text}</span><ArrowRight className="prompt-arrow" size={15} /></button>)}</div></div> : <div className="message-stack">{messages.map((message) => <article key={message.id} className={`message ${message.role === 'user' ? 'user-message' : 'assistant-message'}`}><div className={`message-avatar ${message.role}`}>{message.role === 'user' ? 'Y' : <Sparkles size={15} />}</div><div className="message-body"><div className="message-meta"><b>{message.role === 'user' ? 'You' : 'CODEMONK'}</b><span>{formatDate(message.createdAt)}</span></div><div className="message-copy">{message.content}</div>{message.role === 'assistant' && <MessageMeta message={message} />}</div></article>)}{sending && <div className="typing"><span /><span /><span /> Working with your data…</div>}<div ref={endRef} /></div>}
          </div><div className="composer-wrap"><div className="mode-row"><span className="mode-label">ASK MODE</span><div className="mode-switch">{[{ id: 'unified', label: 'Everything' }, { id: 'data', label: 'Data' }, { id: 'documents', label: 'Documents' }].map((item) => <button key={item.id} className={mode === item.id ? 'mode active' : 'mode'} onClick={() => setMode(item.id)}>{item.label}</button>)}</div>{mode === 'documents' && <select className="doc-select" value={selectedDocument} onChange={(event) => setSelectedDocument(event.target.value)}><option value="">All documents</option>{documents.map((doc) => <option value={doc.id} key={doc.id}>{doc.filename}</option>)}</select>}</div><div className="composer"><textarea ref={textareaRef} value={draft} onChange={(event) => setDraft(event.target.value.slice(0, 2000))} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendMessage() } }} placeholder={mode === 'documents' ? 'Ask a question about your documents…' : mode === 'data' ? 'Ask a question about your uploaded tables…' : 'Ask anything about your data or documents…'} maxLength={2000} rows={2} /><div className="composer-footer"><div className="composer-hint"><span><Zap size={13} /> Grounded in your sources</span><span>{draft.length}/2000</span></div><button className="send-button" disabled={sending || draft.trim().length < 3} onClick={() => sendMessage()} aria-label="Send message">{sending ? <LoaderCircle className="spin" size={17} /> : <Send size={17} />}</button></div></div><p className="composer-note">Enter to send · Shift + Enter for a new line · Ask for a chart to visualize results</p></div></section>
        </>}
        {section === 'data' && <DataWorkspace schema={schema} integrity={integrity} relationships={relationships} csvFiles={csvFiles} loading={loading} busyAction={busyAction} csvInputRef={csvInputRef} uploadFiles={uploadFiles} removeSourceFile={removeSourceFile} loadSchema={loadSchema} runIntegrity={runIntegrity} discoverRelationships={discoverRelationships} />}
        {section === 'documents' && <DocumentsWorkspace documents={documents} activeDocument={activeDocument} setActiveDocument={setActiveDocument} loadDocument={loadDocument} docInputRef={docInputRef} uploadFiles={uploadFiles} removeSourceFile={removeSourceFile} busyAction={busyAction} openDocumentChat={openDocumentChat} />}
        {section === 'analytics' && <AnalyticsWorkspace analytics={analytics} busyAction={busyAction} runAnalytics={runAnalytics} year={year} setYear={setYear} storeId={storeId} setStoreId={setStoreId} />}
      </div>
      {toast && <div className="toast" role="status"><span>{toast}</span><button className="icon-btn tiny muted" onClick={() => setToast('')} aria-label="Dismiss notification"><X size={14} /></button></div>}
    </main>
  </div>
}

export default App
