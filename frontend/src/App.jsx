
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import ChartRenderer from "./components/ChartRenderer";
import CodeMonkDashboard from "./CodeMonkDashboard";

import {
  MessageSquare,
  Plus,
  Send,
  Trash2,
  Bot,
  User,
  Loader2,
  Database,
  FileText,
  Menu,
  PanelLeftClose,
  Upload,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  X,
  Download,
} from "lucide-react";

import {
  sendMessage,
  getChats,
  getChat,
  deleteChat,
  uploadFile,
  getUploads,
  getSchema,
  exportChatPDF,
} from "./services/api";
import { getDemoResponse, previewLocalFile } from "./services/demoMode";
import { createConversationPdf } from "./services/pdfExport";

function App() {
  const [chats, setChats] = useState([]);
  const [activeChat, setActiveChat] = useState(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");

  const [loading, setLoading] = useState(false);
  const [backendAvailable, setBackendAvailable] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(() => window.innerWidth > 960);
  const [error, setError] = useState("");

  // File upload states
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);

  // PDF export state
  const [exportingPDF, setExportingPDF] = useState(false);

  const fileInputRef = useRef(null);
  const messagesEndRef = useRef(null);

  // ------------------------------------------
  // INITIALIZATION
  // ------------------------------------------

  useEffect(() => {
    let cancelled = false;
    getSchema()
      .then(() => {
        if (cancelled) return;
        setBackendAvailable(true);
        loadChats();
        loadUploads();
      })
      .catch(() => {
        if (!cancelled) setBackendAvailable(false);
      });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (messages.length > 0 || loading) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, loading]);

  // ------------------------------------------
  // CHAT FUNCTIONS
  // ------------------------------------------

  const loadChats = async () => {
    try {
      const data = await getChats();
      setChats(data || []);
    } catch (err) {
      console.error(err);
    }
  };

  const loadUploads = async () => {
    try {
      const uploads = await getUploads();
      setUploadedFiles((uploads || []).map((upload) => ({
        id: upload.stored_filename,
        name: upload.original_filename,
        type: upload.file_type,
        status: "success",
        details: upload.database_table
          ? `${upload.rows_imported} rows imported into ${upload.database_table}`
          : `${upload.indexed_chunks} document chunks indexed`,
        uploadedAt: upload.uploaded_at,
      })));
    } catch (err) {
      console.error(err);
    }
  };

  const createNewChat = () => {
    const newId = crypto.randomUUID();

    setActiveChat(newId);
    setMessages([]);
    setQuestion("");
    setError("");
  };

  const openChat = async (chatId) => {
    try {
      setLoading(true);
      setError("");

      const data = await getChat(chatId);

      setActiveChat(chatId);

      // Restore chart payloads saved by the backend. The fallback to
      // `chart` keeps compatibility with messages created by older UI code.
      const restoredMessages = (data.messages || []).map((message) => ({
        ...message,
        citations: message.citations || [],
        chart_data: message.chart_data || message.chart || null,
        sql_query: message.sql_query || "",
        timestamp: message.timestamp || message.created_at || null,
      }));

      setMessages(restoredMessages);
    } catch (err) {
      setError("Unable to load this conversation.");
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleSend = async (event) => {
    event.preventDefault();

    const text = question.trim();

    if (!text || loading) return;

    const chatId = activeChat || crypto.randomUUID();

    setActiveChat(chatId);
    setQuestion("");
    setError("");

    const userMessage = {
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
      citations: [],
    };

    setMessages((previous) => [
      ...previous,
      userMessage,
    ]);

    setLoading(true);

    try {
      const response = backendAvailable
        ? await sendMessage(text, chatId)
        : getDemoResponse(text, messages);

      const assistantMessage = {
        role: "assistant",
        content: response.answer,
        citations: response.citations || [],
        // The API returns `chart`; the database stores it as `chart_data`.
        chart_data: response.chart || response.chart_data || null,
        sql_query: response.sql_query || "",
        timestamp: response.timestamp || new Date().toISOString(),
      };

      setMessages((previous) => [
        ...previous,
        assistantMessage,
      ]);

      if (backendAvailable) await loadChats();
    } catch (err) {
      console.error(err);

      setError(
        err.response?.data?.detail ||
        "Something went wrong. Check whether the backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  const handleDeleteChat = async (event, chatId) => {
    event.stopPropagation();

    const confirmed = window.confirm(
      "Are you sure you want to delete this conversation?"
    );

    if (!confirmed) return;

    try {
      await deleteChat(chatId);

      if (activeChat === chatId) {
        setActiveChat(null);
        setMessages([]);
      }

      await loadChats();
    } catch (err) {
      console.error(err);
      setError("Unable to delete conversation.");
    }
  };

  // ------------------------------------------
  // PDF EXPORT
  // ------------------------------------------

  const handleExportPDF = async () => {
    if (!activeChat || messages.length === 0) {
      setError("There is no conversation to export.");
      return;
    }

    try {
      setExportingPDF(true);
      setError("");

      const pdfBlob = backendAvailable
        ? await exportChatPDF(activeChat)
        : createConversationPdf(messages, activeChat);

      const url = window.URL.createObjectURL(
        new Blob([pdfBlob], {
          type: "application/pdf",
        })
      );

      const link = document.createElement("a");

      link.href = url;
      link.download = `CODEMONK_Conversation_${activeChat}.pdf`;

      document.body.appendChild(link);
      link.click();
      link.remove();

      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch (err) {
      console.error(err);

      setError(
        err.response?.data?.detail ||
        "Unable to export conversation PDF."
      );
    } finally {
      setExportingPDF(false);
    }
  };

  // ------------------------------------------
  // FILE UPLOAD
  // ------------------------------------------

  const handleFileUpload = async (event) => {
    const files = Array.from(
      event.target.files ||
      event.dataTransfer?.files ||
      []
    );

    if (!files.length || uploading) return;

    setUploading(true);
    setError("");

    for (const file of files) {
      const extension = file.name
        .split(".")
        .pop()
        .toLowerCase();

      if (!["csv", "pdf", "docx", "txt"].includes(extension)) {
        setUploadedFiles((previous) => [
          {
            id: crypto.randomUUID(),
            name: file.name,
            status: "failed",
            message: "Unsupported file format.",
          },
          ...previous,
        ]);

        continue;
      }

      if (file.size > 20 * 1024 * 1024) {
        setUploadedFiles((previous) => [
          {
            id: crypto.randomUUID(),
            name: file.name,
            status: "failed",
            message: "File exceeds the 20 MB limit.",
          },
          ...previous,
        ]);

        continue;
      }

      const temporaryId = crypto.randomUUID();

      setUploadedFiles((previous) => [
        {
          id: temporaryId,
          name: file.name,
          status: "uploading",
        },
        ...previous,
      ]);

      try {
        if (!backendAvailable) {
          const details = await previewLocalFile(file, extension);
          setUploadedFiles((previous) => previous.map((item) =>
            item.id === temporaryId
              ? { ...item, type: extension, status: "success", details }
              : item
          ));
          continue;
        }

        const result = await uploadFile(file);

        const details =
          result.database_status === "ingested"
            ? `${result.rows_imported} rows imported into ${result.database_table}`
            : `${result.indexed_chunks} document chunks indexed`;

        setUploadedFiles((previous) =>
          previous.map((item) =>
            item.id === temporaryId
              ? {
                  ...item,
                  id: result.stored_filename,
                  name: result.original_filename,
                  type: result.file_type,
                  status: "success",
                  details,
                  uploadedAt: result.uploaded_at,
                }
              : item
          )
        );
      } catch (err) {
        console.error(err);

        setUploadedFiles((previous) =>
          previous.map((item) =>
            item.id === temporaryId
              ? {
                  ...item,
                  status: "failed",
                  message:
                    err.response?.data?.detail ||
                    "File upload failed.",
                }
              : item
          )
        );
      }
    }

    setUploading(false);

    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const removeUploadedFile = (id) => {
    setUploadedFiles((previous) =>
      previous.filter((file) => file.id !== id)
    );
  };

  // ------------------------------------------
  // HELPER FUNCTIONS
  // ------------------------------------------

  const formatDate = (value) => {
    if (!value) return "";

    return new Date(value).toLocaleDateString(
      undefined,
      {
        day: "numeric",
        month: "short",
      }
    );
  };

  const formatMessageTime = (value) => {
    if (!value) return "";

    return new Date(value).toLocaleTimeString(
      undefined,
      {
        hour: "2-digit",
        minute: "2-digit",
      }
    );
  };

  // ------------------------------------------
  // USER INTERFACE
  // ------------------------------------------

  return (
    <div className="flex h-screen overflow-hidden bg-slate-50">

      {/* SIDEBAR */}

      <aside
        className={`${
          sidebarOpen ? "w-72" : "w-0"
        } flex-shrink-0 overflow-hidden border-r border-slate-200 bg-white transition-all duration-300`}
      >
        <div className="flex h-full w-72 flex-col">

          <div className="flex items-center gap-3 border-b border-slate-100 p-5">

            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-600 text-white">
              <Bot size={23} />
            </div>

            <div>
              <h1 className="font-bold text-slate-800">
                CODEMONK 2.0
              </h1>

              <p className="text-xs text-slate-500">
                Database intelligence
              </p>
            </div>

          </div>

          {/* NEW CHAT */}

          <div className="p-4">
            <button
              onClick={createNewChat}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 px-4 py-3 font-medium text-white shadow-sm transition hover:bg-blue-700"
            >
              <Plus size={19} />
              New Chat
            </button>
          </div>

          {/* CHAT HISTORY */}

          <div className="flex-1 overflow-y-auto px-3">

            <p className="px-3 pb-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Recent Conversations
            </p>

            {chats.map((chat) => (
              <div
                key={chat.chat_id}
                onClick={() => openChat(chat.chat_id)}
                className={`group mb-1 flex cursor-pointer items-center gap-2 rounded-xl px-3 py-3 transition ${
                  activeChat === chat.chat_id
                    ? "bg-blue-50 text-blue-700"
                    : "text-slate-600 hover:bg-slate-100"
                }`}
              >

                <MessageSquare
                  size={17}
                  className="flex-shrink-0"
                />

                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">
                    {chat.title}
                  </p>

                  <p className="text-xs text-slate-400">
                    {formatDate(chat.updated_at)}
                  </p>
                </div>

                <button
                  onClick={(event) =>
                    handleDeleteChat(event, chat.chat_id)
                  }
                  className="rounded-lg p-1 text-slate-400 opacity-0 hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                  title="Delete conversation"
                >
                  <Trash2 size={15} />
                </button>

              </div>
            ))}

            {chats.length === 0 && (
              <p className="px-3 py-5 text-center text-sm text-slate-400">
                No conversations yet.
              </p>
            )}

          </div>

          {/* USER PROFILE */}

          <div className="border-t border-slate-100 p-4">
            <div className="flex items-center gap-2 rounded-xl bg-slate-50 p-3">

              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-100 text-blue-700">
                <User size={18} />
              </div>

              <div>
                <p className="text-sm font-semibold text-slate-700">
                  Workspace
                </p>

                <p className="text-xs text-slate-400">
                  AI Assistant
                </p>
              </div>

            </div>
          </div>

        </div>
      </aside>

      {/* MAIN AREA */}

      <main className="flex min-w-0 flex-1 flex-col">

        {/* HEADER */}

        <header className="flex h-16 flex-shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5">

          <div className="flex items-center gap-3">

            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"
              title="Toggle sidebar"
            >
              {sidebarOpen ? (
                <PanelLeftClose size={20} />
              ) : (
                <Menu size={20} />
              )}
            </button>

            <div>
              <h2 className="font-semibold text-slate-800">
                Database Assistant
              </h2>

              <p className="text-xs text-slate-400">
                CODEMONK 2.0 · LangGraph + Gemini
              </p>
            </div>

          </div>

          <div className="flex items-center gap-3">

            {/* EXPORT PDF */}

            <button
              onClick={handleExportPDF}
              disabled={
                !activeChat ||
                messages.length === 0 ||
                exportingPDF
              }
              className="flex items-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-sm font-medium text-blue-700 transition hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {exportingPDF ? (
                <Loader2 size={16} className="animate-spin" />
              ) : (
                <Download size={16} />
              )}

              {exportingPDF ? "Exporting..." : "Export PDF"}
            </button>

            {/* BACKEND STATUS */}

            <div className={`flex items-center gap-2 rounded-full px-3 py-1.5 ${backendAvailable ? "bg-green-50" : "bg-indigo-50"}`}>

              <span className={`h-2 w-2 rounded-full ${backendAvailable ? "bg-green-500" : "bg-indigo-400"}`} />

              <span className={`text-xs font-medium ${backendAvailable ? "text-green-700" : "text-indigo-700"}`}>
                {backendAvailable ? "Live backend" : "Local demo mode"}
              </span>

            </div>

          </div>

        </header>

        {/* MESSAGES */}

        <section className="flex-1 overflow-y-auto">

          <div className={`mx-auto w-full ${messages.length === 0 ? "max-w-6xl px-6 py-7" : "max-w-4xl px-5 py-8"}`}>

            {messages.length === 0 && (
              <CodeMonkDashboard onAsk={setQuestion} onUpload={() => fileInputRef.current?.click()} />
            )}

            <div className="space-y-7">

              {messages.map((message, index) => (
                <div
                  key={message.id || index}
                  className={`flex gap-3 ${
                    message.role === "user"
                      ? "flex-row-reverse"
                      : "flex-row"
                  }`}
                >

                  {/* AVATAR */}

                  <div
                    className={`flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-full ${
                      message.role === "user"
                        ? "bg-slate-200 text-slate-700"
                        : "bg-blue-600 text-white"
                    }`}
                  >
                    {message.role === "user" ? (
                      <User size={18} />
                    ) : (
                      <Bot size={19} />
                    )}
                  </div>

                  {/* MESSAGE CONTENT */}

                  <div
                    className={`min-w-0 max-w-[85%] rounded-2xl px-5 py-4 ${
                      message.role === "user"
                        ? "bg-blue-600 text-white"
                        : "border border-slate-200 bg-white text-slate-800 shadow-sm"
                    }`}
                  >

                    <div
                      className={`prose prose-sm max-w-none ${
                        message.role === "user"
                          ? "prose-invert"
                          : "prose-slate"
                      }`}
                    >
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                      >
                        {message.content}
                      </ReactMarkdown>
                    </div>

                    {/* CHART RENDERING */}

                    {message.role === "assistant" &&
                      (message.chart_data || message.chart) && (
                        <ChartRenderer
                          chart={message.chart_data || message.chart}
                        />
                    )}

                    {/* TIMESTAMP */}

                    {message.timestamp && (
                      <p className="mt-2 text-right text-[10px] text-slate-400">
                        {formatMessageTime(message.timestamp)}
                      </p>
                    )}

                    {/* CITATIONS */}

                    {message.role === "assistant" &&
                      message.citations?.length > 0 && (
                        <div className="mt-5 border-t border-slate-100 pt-4">

                          <p className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-slate-500">
                            <FileText size={14} />
                            Sources and citations
                          </p>

                          <div className="space-y-2">

                            {message.citations.map((citation, i) => (
                              <div
                                key={i}
                                className="rounded-lg bg-slate-50 p-3 text-xs"
                              >

                                <div className="flex items-center gap-2 font-semibold text-slate-700">

                                  {citation.type === "database" ? (
                                    <Database size={14} />
                                  ) : (
                                    <FileText size={14} />
                                  )}

                                  {citation.citation_id || `SOURCE-${i + 1}`}

                                </div>

                                <p className="mt-1 break-words text-slate-600">
                                  {citation.source}
                                </p>

                                {citation.document_date &&
                                  citation.document_date !== "unknown" && (
                                    <p className="mt-1 text-slate-400">
                                      Document date: {citation.document_date}
                                    </p>
                                  )}

                                {citation.page && citation.page !== "unknown" && (
                                  <p className="mt-1 text-slate-400">
                                    Page: {citation.page}
                                  </p>
                                )}

                                {citation.section && citation.section !== "unknown" && (
                                  <p className="mt-1 text-slate-400">
                                    Section: {citation.section}
                                  </p>
                                )}

                                {citation.version_status &&
                                  citation.version_status !== "undated" && (
                                    <p className="mt-1 text-slate-400">
                                      Version: {citation.version_status}
                                    </p>
                                  )}

                                {citation.tables?.length > 0 && (
                                  <p className="mt-1 text-slate-400">
                                    Tables: {citation.tables.join(", ")}
                                  </p>
                                )}

                                {citation.query && (
                                  <p className="mt-1 break-words text-slate-500">
                                    Search query: {citation.query}
                                    {Number.isInteger(citation.match_count)
                                      ? ` (${citation.match_count} matches)`
                                      : ""}
                                  </p>
                                )}

                                {citation.excerpt && (
                                  <p className="mt-2 whitespace-pre-wrap break-words text-slate-500">
                                    {citation.excerpt}
                                  </p>
                                )}

                                {(citation.executed_query ||
                                  (citation.type === "database" && message.sql_query)) && (
                                  <details className="mt-2">
                                    <summary className="cursor-pointer font-medium text-blue-700">
                                      View calculation SQL
                                    </summary>
                                    <pre className="mt-2 max-h-48 overflow-auto rounded bg-slate-900 p-2 text-[10px] text-slate-100">
                                      {citation.executed_query ||
                                        (citation.type === "database" && message.sql_query)}
                                    </pre>
                                  </details>
                                )}

                              </div>
                            ))}

                          </div>

                        </div>
                      )}

                  </div>

                </div>
              ))}

              {/* THINKING INDICATOR */}

              {loading && (
                <div className="flex items-center gap-3">

                  <div className="flex h-9 w-9 items-center justify-center rounded-full bg-blue-600 text-white">
                    <Bot size={19} />
                  </div>

                  <div className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-500">
                    <Loader2 size={16} className="animate-spin" />
                    Thinking...
                  </div>

                </div>
              )}

              <div ref={messagesEndRef} />

            </div>

          </div>

        </section>

        {/* ERROR */}

        {error && (
          <div className="mx-auto w-full max-w-4xl px-5">

            <div className="mb-2 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </div>

          </div>
        )}

        {/* UPLOAD AND MESSAGE INPUT */}

        <footer className="flex-shrink-0 border-t border-slate-200 bg-white p-5">

          <div className="mx-auto mb-4 max-w-4xl">

            {/* FILE INPUT */}

            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".csv,.pdf,.docx,.txt"
              className="hidden"
              onChange={handleFileUpload}
            />

            {/* DROP ZONE */}

            <div
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={(event) => {
                event.preventDefault();
                setDragging(false);
              }}
              onDrop={(event) => {
                event.preventDefault();
                setDragging(false);
                handleFileUpload(event);
              }}
              onClick={() => {
                if (!uploading) {
                  fileInputRef.current?.click();
                }
              }}
              className={`flex cursor-pointer items-center gap-3 rounded-xl border-2 border-dashed p-3 transition ${
                dragging
                  ? "border-blue-500 bg-blue-50"
                  : "border-slate-200 bg-slate-50 hover:border-blue-300"
              }`}
            >

              <div className="rounded-lg bg-blue-100 p-2 text-blue-700">
                <Upload size={20} />
              </div>

              <div className="min-w-0 flex-1">

                <p className="text-sm font-semibold text-slate-700">
                  Upload your files
                </p>

                <p className="text-xs text-slate-500">
                  Drag and drop or click to browse
                </p>

                <p className="mt-1 text-[11px] text-slate-400">
                  CSV, PDF, DOCX, TXT · Maximum 20 MB per file
                </p>

              </div>

              {uploading && (
                <Loader2
                  size={20}
                  className="animate-spin text-blue-600"
                />
              )}

            </div>

            {/* UPLOADED FILES */}

            {uploadedFiles.length > 0 && (
              <div className="mt-3 max-h-40 space-y-2 overflow-y-auto">

                {uploadedFiles.map((file) => (
                  <div
                    key={file.id}
                    className="flex items-start gap-3 rounded-lg border border-slate-100 bg-white p-3"
                  >

                    <div className="mt-1 text-blue-600">
                      {file.type === "csv" ? (
                        <FileSpreadsheet size={18} />
                      ) : (
                        <FileText size={18} />
                      )}
                    </div>

                    <div className="min-w-0 flex-1">

                      <p className="break-all text-sm font-medium text-slate-700">
                        {file.name}
                      </p>

                      <p className="mt-1 text-xs text-slate-500">
                        {file.status === "success"
                          ? file.details
                          : file.status === "uploading"
                            ? "Uploading and processing..."
                            : file.message}
                      </p>

                    </div>

                    {file.status === "success" && (
                      <CheckCircle2
                        size={18}
                        className="flex-shrink-0 text-green-600"
                      />
                    )}

                    {file.status === "failed" && (
                      <AlertCircle
                        size={18}
                        className="flex-shrink-0 text-red-500"
                      />
                    )}

                    {file.status === "uploading" && (
                      <Loader2
                        size={18}
                        className="flex-shrink-0 animate-spin text-blue-600"
                      />
                    )}

                    <button
                      type="button"
                      onClick={() => removeUploadedFile(file.id)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-100 hover:text-red-500"
                      title="Remove from display"
                    >
                      <X size={15} />
                    </button>

                  </div>
                ))}

              </div>
            )}

          </div>

          {/* CHAT INPUT */}

          <form
            onSubmit={handleSend}
            className="mx-auto max-w-4xl"
          >

            <div className="flex items-end gap-3 rounded-2xl border border-slate-300 bg-white p-3 shadow-sm transition focus-within:border-blue-400 focus-within:ring-2 focus-within:ring-blue-100">

              <textarea
                value={question}
                onChange={(event) =>
                  setQuestion(event.target.value)
                }
                onKeyDown={(event) => {
                  if (
                    event.key === "Enter" &&
                    !event.shiftKey
                  ) {
                    event.preventDefault();
                    handleSend(event);
                  }
                }}
                placeholder="Ask CODEMONK about your data..."
                rows={1}
                className="max-h-36 min-h-10 flex-1 resize-y border-0 bg-transparent px-2 py-2 text-sm text-slate-700 outline-none placeholder:text-slate-400"
              />

              <button
                type="submit"
                disabled={!question.trim() || loading}
                className="flex h-10 w-10 flex-shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-slate-300"
                title="Send message"
              >
                {loading ? (
                  <Loader2
                    size={19}
                    className="animate-spin"
                  />
                ) : (
                  <Send size={18} />
                )}
              </button>

            </div>

            <p className="mt-3 text-center text-xs text-slate-400">
              CODEMONK can make mistakes. Review the generated SQL and cited sources.
            </p>

          </form>

        </footer>

      </main>

    </div>
  );
}

export default App;
