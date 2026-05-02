import { useState, useEffect, useRef, useCallback } from "react";
import StatusBadge from "../components/StatusBadge.jsx";

const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

const TH = ({ children }) => (
  <th style={{ padding: "10px 14px", textAlign: "left", fontWeight: 600,
    fontSize: 11, letterSpacing: ".06em", color: "#556",
    borderBottom: "1px solid #1c2030", whiteSpace: "nowrap" }}>
    {children}
  </th>
);
const TD = ({ children, style }) => (
  <td style={{ padding: "11px 14px", fontSize: 13, color: "#aab",
    borderBottom: "1px solid #13161f", verticalAlign: "middle", ...style }}>
    {children}
  </td>
);

function formatDate(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

export default function Documents() {
  const [docs, setDocs]         = useState([]);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [staged, setStaged]     = useState(null);
  const [sourceType, setSourceType] = useState("policy");
  const [error, setError]       = useState("");
  const fileRef = useRef(null);
  const pollRefs = useRef({});

  const fetchDocs = useCallback(async () => {
    try {
      const r = await fetch(`${API}/api/documents`);
      const data = await r.json();
      setDocs(data);
    } catch {
      // silently ignore network errors while server may not be running
    }
  }, []);

  useEffect(() => {
    fetchDocs();
  }, [fetchDocs]);

  const pollStatus = useCallback((id) => {
    if (pollRefs.current[id]) return;
    pollRefs.current[id] = setInterval(async () => {
      try {
        const r = await fetch(`${API}/api/documents/${id}/status`);
        const { status, chunk_count } = await r.json();
        setDocs(prev => prev.map(d => d.id === id ? { ...d, status, chunk_count } : d));
        if (status === "complete" || status === "failed") {
          clearInterval(pollRefs.current[id]);
          delete pollRefs.current[id];
        }
      } catch {
        clearInterval(pollRefs.current[id]);
        delete pollRefs.current[id];
      }
    }, 3000);
  }, []);

  useEffect(() => {
    docs.forEach(d => {
      if (d.status === "pending" || d.status === "processing") pollStatus(d.id);
    });
    return () => {
      Object.values(pollRefs.current).forEach(clearInterval);
    };
  }, [docs, pollStatus]);

  const handleFile = (file) => {
    if (!file) return;
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["pdf", "txt"].includes(ext)) {
      setError("Only .pdf and .txt files are supported.");
      return;
    }
    setError("");
    setStaged(file);
  };

  const handleUpload = async () => {
    if (!staged) return;
    setUploading(true);
    setError("");
    const form = new FormData();
    form.append("file", staged);
    form.append("source_type", sourceType);
    try {
      const r = await fetch(`${API}/api/documents/ingest`, { method: "POST", body: form });
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        throw new Error(err.detail || r.statusText);
      }
      const doc = await r.json();
      setDocs(prev => [doc, ...prev]);
      setStaged(null);
      pollStatus(doc.id);
    } catch (e) {
      setError(e.message);
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Delete this document?")) return;
    await fetch(`${API}/api/documents/${id}`, { method: "DELETE" });
    clearInterval(pollRefs.current[id]);
    delete pollRefs.current[id];
    setDocs(prev => prev.filter(d => d.id !== id));
  };

  return (
    <div style={{ minHeight: "100vh", background: "#0c0e16", color: "#dde1ef",
      fontFamily: "'DM Sans', sans-serif", padding: "32px 40px" }}>

      {/* Header */}
      <div style={{ marginBottom: 32 }}>
        <div style={{ fontSize: 10, letterSpacing: ".12em", color: "#3a4060", marginBottom: 6 }}>
          BFSI COPILOT
        </div>
        <div style={{ fontSize: 22, fontWeight: 700, letterSpacing: "-.02em" }}>
          📄 Document Library
        </div>
        <div style={{ fontSize: 13, color: "#556", marginTop: 4 }}>
          Ingest PDFs into FAISS + Neo4j for Policy Q&A retrieval
        </div>
      </div>

      {/* Upload zone */}
      <div
        onDragOver={e => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={e => {
          e.preventDefault(); setDragging(false);
          handleFile(e.dataTransfer.files[0]);
        }}
        onClick={() => fileRef.current?.click()}
        style={{
          border: `2px dashed ${dragging ? "#4f7ef7" : "#1c2030"}`,
          borderRadius: 12, padding: "36px 24px", textAlign: "center",
          cursor: "pointer", background: dragging ? "rgba(79,126,247,.05)" : "#10131c",
          transition: "all .2s", marginBottom: 20,
        }}
      >
        <input ref={fileRef} type="file" accept=".pdf,.txt" style={{ display: "none" }}
          onChange={e => handleFile(e.target.files[0])} />
        {staged ? (
          <div>
            <div style={{ fontSize: 28, marginBottom: 6 }}>📎</div>
            <div style={{ fontWeight: 600, fontSize: 14 }}>{staged.name}</div>
            <div style={{ fontSize: 12, color: "#556", marginTop: 3 }}>
              {(staged.size / 1024).toFixed(1)} KB
            </div>
          </div>
        ) : (
          <div>
            <div style={{ fontSize: 28, marginBottom: 8 }}>⬆</div>
            <div style={{ fontSize: 14, color: "#aab" }}>
              Drop a PDF or .txt here, or click to browse
            </div>
            <div style={{ fontSize: 11, color: "#556", marginTop: 4 }}>
              Supported: .pdf · .txt
            </div>
          </div>
        )}
      </div>

      {staged && (
        <div style={{ display: "flex", gap: 12, alignItems: "center", marginBottom: 24 }}>
          <select value={sourceType} onChange={e => setSourceType(e.target.value)}
            style={{ padding: "8px 12px", borderRadius: 8, border: "1px solid #1c2030",
              background: "#10131c", color: "#dde1ef", fontSize: 13, fontFamily: "inherit" }}>
            {["policy", "sop", "circular", "icd"].map(t => (
              <option key={t} value={t}>{t.toUpperCase()}</option>
            ))}
          </select>
          <button onClick={handleUpload} disabled={uploading}
            style={{ padding: "9px 22px", borderRadius: 8, border: "none",
              background: uploading ? "#1c2030" : "#4f7ef7",
              color: "#fff", fontFamily: "inherit", fontWeight: 600,
              fontSize: 13, cursor: uploading ? "not-allowed" : "pointer" }}>
            {uploading ? "Uploading…" : "Ingest"}
          </button>
          <button onClick={() => setStaged(null)}
            style={{ padding: "9px 16px", borderRadius: 8,
              border: "1px solid #1c2030", background: "transparent",
              color: "#aab", fontFamily: "inherit", fontSize: 13, cursor: "pointer" }}>
            Cancel
          </button>
        </div>
      )}

      {error && (
        <div style={{ padding: "10px 14px", borderRadius: 8, background: "rgba(226,75,74,.12)",
          border: "1px solid rgba(226,75,74,.3)", color: "#e24b4a",
          fontSize: 13, marginBottom: 20 }}>
          {error}
        </div>
      )}

      {/* Table */}
      <div style={{ border: "1px solid #1c2030", borderRadius: 10, overflow: "hidden" }}>
        <table style={{ width: "100%", borderCollapse: "collapse" }}>
          <thead style={{ background: "#10131c" }}>
            <tr>
              <TH>Filename</TH>
              <TH>Type</TH>
              <TH>Status</TH>
              <TH>Chunks</TH>
              <TH>Ingested</TH>
              <TH></TH>
            </tr>
          </thead>
          <tbody>
            {docs.length === 0 ? (
              <tr>
                <td colSpan={6} style={{ padding: "32px", textAlign: "center",
                  fontSize: 13, color: "#3a4060" }}>
                  No documents ingested yet.
                </td>
              </tr>
            ) : docs.map(doc => (
              <tr key={doc.id}>
                <TD style={{ color: "#dde1ef", fontWeight: 500, maxWidth: 260,
                  overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {doc.filename}
                </TD>
                <TD>
                  <span style={{ fontFamily: "monospace", fontSize: 11,
                    color: "#4f7ef7", textTransform: "uppercase" }}>
                    {doc.source_type}
                  </span>
                </TD>
                <TD><StatusBadge status={doc.status} /></TD>
                <TD>{doc.chunk_count > 0 ? doc.chunk_count : "—"}</TD>
                <TD>{formatDate(doc.ingested_at)}</TD>
                <TD>
                  <button onClick={() => handleDelete(doc.id)}
                    style={{ padding: "5px 12px", borderRadius: 6,
                      border: "1px solid rgba(226,75,74,.3)",
                      background: "transparent", color: "#e24b4a",
                      fontFamily: "inherit", fontSize: 11, cursor: "pointer" }}>
                    Delete
                  </button>
                </TD>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
