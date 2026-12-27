import { useEffect, useState } from "react";
import api, { createTicket, deleteTicket } from "./api";
import Toast from "./components/Toast";
import "./App.css";

export default function App() {
  const [token, setToken] = useState(localStorage.getItem("access_token") || "");
  const [orgSlug, setOrgSlug] = useState("beta-corp");
  const [email, setEmail] = useState("admin@beta.com");
  const [password, setPassword] = useState("Password123!");
  const [authError, setAuthError] = useState("");

  const [tickets, setTickets] = useState([]);
  const [search, setSearch] = useState("");
  const [selectedTicket, setSelectedTicket] = useState(null);

  const [newSubject, setNewSubject] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [newPriority, setNewPriority] = useState("medium");

  const [messages, setMessages] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [messageBody, setMessageBody] = useState("");
  const [isInternal, setIsInternal] = useState(false);

  const [toast, setToast] = useState(null);
  const [isCreating, setIsCreating] = useState(false);
  const [deletingId, setDeletingId] = useState(null);
  const [isUpdating, setIsUpdating] = useState(false);
  const [isSendingMsg, setIsSendingMsg] = useState(false);

  const showToast = (message, type = "success") => {
    setToast({ message, type });
  };

  const loadTickets = async (query = "") => {
    try {
      const res = await api.get("/tickets", {
        params: query ? { q: query, limit: 50, offset: 0 } : { limit: 50, offset: 0 },
      });
      setTickets(res.data);
    } catch (err) {
      if (err.response?.status === 401) handleLogout();
    }
  };

  const loadTicketDetails = async (ticket) => {
    setSelectedTicket(ticket);
    try {
      const [msgRes, logRes] = await Promise.all([
        api.get(`/tickets/${ticket.id}/messages`),
        api.get(`/tickets/${ticket.id}/audit-logs`),
      ]);
      setMessages(msgRes.data);
      setAuditLogs(logRes.data);
    } catch (err) {
      console.error("Failed to load details", err);
      showToast("Failed to load ticket details", "error");
    }
  };

  useEffect(() => {
    if (token) {
      loadTickets();
    }
  }, [token]);

  const handleLogin = async (e) => {
    e.preventDefault();
    setAuthError("");
    try {
      const res = await api.post("/auth/login", {
        org_slug: orgSlug,
        email,
        password,
      });
      localStorage.setItem("access_token", res.data.access_token);
      if (res.data.csrf_token) {
        localStorage.setItem("csrf_token", res.data.csrf_token);
      }
      setToken(res.data.access_token);
    } catch (err) {
      setAuthError(err.response?.data?.detail || "Login failed");
    }
  };

  const handleLogout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("csrf_token");
    setToken("");
    setTickets([]);
    setSelectedTicket(null);
    setMessages([]);
    setAuditLogs([]);
  };

  const handleCreateTicket = async (e) => {
    e.preventDefault();
    if (!newSubject.trim()) return;
    setIsCreating(true);
    try {
      const created = await createTicket({
        subject: newSubject,
        description: newDesc,
        priority: newPriority,
      });
      setNewSubject("");
      setNewDesc("");
      await loadTickets(search);
      await loadTicketDetails(created);
      showToast("Ticket created successfully");
    } catch (err) {
      console.error("Create ticket error", err);
      showToast(err.response?.data?.detail || "Failed to create ticket", "error");
    } finally {
      setIsCreating(false);
    }
  };

  const handleUpdateTicket = async (updates) => {
    if (!selectedTicket) return;
    setIsUpdating(true);
    try {
      const res = await api.patch(`/tickets/${selectedTicket.id}`, updates);
      await loadTickets(search);
      await loadTicketDetails(res.data);
      showToast("Ticket updated");
    } catch (err) {
      console.error("Update ticket error", err);
      showToast(err.response?.data?.detail || "Failed to update ticket", "error");
    } finally {
      setIsUpdating(false);
    }
  };

  const handleDeleteTicket = async (ticketId) => {
    if (!window.confirm("Are you sure you want to delete this ticket?")) return;
    setDeletingId(ticketId);
    try {
      await deleteTicket(ticketId);
      setTickets((prev) => prev.filter((t) => t.id !== ticketId));
      if (selectedTicket?.id === ticketId) {
        setSelectedTicket(null);
        setMessages([]);
        setAuditLogs([]);
      }
      showToast("Ticket deleted");
    } catch (err) {
      console.error("Delete ticket error", err);
      showToast(err.response?.data?.detail || "Failed to delete ticket", "error");
    } finally {
      setDeletingId(null);
    }
  };

  const handleAddMessage = async (e) => {
    e.preventDefault();
    if (!selectedTicket || !messageBody.trim()) return;
    setIsSendingMsg(true);
    try {
      await api.post(`/tickets/${selectedTicket.id}/messages`, {
        body: messageBody,
        is_internal: isInternal,
      });
      setMessageBody("");
      await loadTicketDetails(selectedTicket);
      showToast(isInternal ? "Internal note added" : "Reply sent");
    } catch (err) {
      console.error("Add message error", err);
      showToast(err.response?.data?.detail || "Failed to send message", "error");
    } finally {
      setIsSendingMsg(false);
    }
  };

  if (!token) {
    return (
      <div className="login-page">
        <form className="login-card" onSubmit={handleLogin}>
          <h1>DeskSphere</h1>
          <p className="subtitle">Multi-Tenant Support Portal</p>
          {authError && <div className="error-box">{authError}</div>}
          <label>Organization Slug</label>
          <input value={orgSlug} onChange={(e) => setOrgSlug(e.target.value)} required />
          <label>Email</label>
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          <label>Password</label>
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          <button type="submit">Sign In</button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">DeskSphere</div>
        <button className="btn-secondary" onClick={handleLogout}>Logout</button>
      </header>

      <div className="workspace">
        <aside className="sidebar">
          <div className="search-row">
            <input
              placeholder="Search tickets..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button onClick={() => loadTickets(search)}>Search</button>
          </div>

          <form className="create-box" onSubmit={handleCreateTicket}>
            <h3>New Ticket</h3>
            <input
              placeholder="Subject"
              value={newSubject}
              onChange={(e) => setNewSubject(e.target.value)}
              required
            />
            <textarea
              placeholder="Description"
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
              rows={2}
            />
            <select value={newPriority} onChange={(e) => setNewPriority(e.target.value)}>
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
              <option value="urgent">urgent</option>
            </select>
            <button type="submit" disabled={isCreating}>
              {isCreating ? "Creating..." : "Create Ticket"}
            </button>
          </form>

          <div className="ticket-list">
            {tickets.map((t) => (
              <div
                key={t.id}
                className={`ticket-item ${selectedTicket?.id === t.id ? "active" : ""}`}
                onClick={() => loadTicketDetails(t)}
              >
                <div className="ticket-title">{t.subject || t.title}</div>
                <div className="ticket-meta">
                  <span className="badge">{t.status}</span>
                  <span className="badge">{t.priority}</span>
                </div>
              </div>
            ))}
          </div>
        </aside>

        <main className="detail-pane">
          {!selectedTicket ? (
            <div className="empty-state">Select a ticket to view messages and audit logs.</div>
          ) : (
            <>
              <div className="detail-header">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px" }}>
                  <h2>{selectedTicket.subject || selectedTicket.title}</h2>
                  <button
                    onClick={() => handleDeleteTicket(selectedTicket.id)}
                    disabled={deletingId === selectedTicket.id}
                    style={{
                      backgroundColor: "#ef4444",
                      color: "#fff",
                      border: "none",
                      padding: "6px 12px",
                      borderRadius: "6px",
                      cursor: deletingId === selectedTicket.id ? "not-allowed" : "pointer",
                    }}
                  >
                    {deletingId === selectedTicket.id ? "Deleting..." : "Delete"}
                  </button>
                </div>
                <p>{selectedTicket.description}</p>
                <div className="ticket-controls">
                  <div className="control-group">
                    <label>Status</label>
                    <select
                      value={selectedTicket.status}
                      disabled={isUpdating}
                      onChange={(e) => handleUpdateTicket({ status: e.target.value })}
                    >
                      <option value="open">open</option>
                      <option value="in_progress">in_progress</option>
                      <option value="pending">pending</option>
                      <option value="resolved">resolved</option>
                      <option value="closed">closed</option>
                    </select>
                  </div>
                  <div className="control-group">
                    <label>Priority</label>
                    <select
                      value={selectedTicket.priority}
                      disabled={isUpdating}
                      onChange={(e) => handleUpdateTicket({ priority: e.target.value })}
                    >
                      <option value="low">low</option>
                      <option value="medium">medium</option>
                      <option value="high">high</option>
                      <option value="urgent">urgent</option>
                    </select>
                  </div>
                </div>
              </div>

              <section className="panel">
                <h3>Messages</h3>
                <div className="messages-list">
                  {messages.map((m) => (
                    <div key={m.id} className={`msg-card ${m.is_internal ? "internal" : ""}`}>
                      <div className="msg-meta">
                        <span>{m.is_internal ? "Internal Note" : "Public Reply"}</span>
                        <span>{new Date(m.created_at).toLocaleString()}</span>
                      </div>
                      <p>{m.body}</p>
                    </div>
                  ))}
                </div>
                <form className="msg-form" onSubmit={handleAddMessage}>
                  <textarea
                    placeholder="Write a reply or internal note..."
                    value={messageBody}
                    onChange={(e) => setMessageBody(e.target.value)}
                    rows={2}
                    required
                  />
                  <div className="msg-actions">
                    <label className="checkbox-label">
                      <input
                        type="checkbox"
                        checked={isInternal}
                        onChange={(e) => setIsInternal(e.target.checked)}
                      />
                      Internal note
                    </label>
                    <button type="submit" disabled={isSendingMsg}>
                      {isSendingMsg ? "Sending..." : "Send"}
                    </button>
                  </div>
                </form>
              </section>

              <section className="panel">
                <h3>Audit Logs</h3>
                <div className="audit-list">
                  {auditLogs.map((log) => (
                    <div key={log.id} className="audit-item">
                      <strong>{log.action}</strong>
                      <span>{new Date(log.created_at).toLocaleString()}</span>
                    </div>
                  ))}
                </div>
              </section>
            </>
          )}
        </main>
      </div>

      <Toast toast={toast} onClose={() => setToast(null)} />
    </div>
  );
}
