import axios from "axios";

const api = axios.create({
  baseURL: "http://127.0.0.1:8000/api/v1",
  withCredentials: true,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  const csrf = localStorage.getItem("csrf_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  if (csrf) {
    config.headers["X-CSRF-Token"] = csrf;
  }
  return config;
});

// Create Ticket with automatic Idempotency-Key
export async function createTicket(payload, idempotencyKey = crypto.randomUUID()) {
  const { data } = await api.post("/tickets", payload, {
    headers: {
      "Idempotency-Key": idempotencyKey,
    },
  });
  return data;
}

// Delete Ticket (ORG_ADMIN / SUPER_ADMIN only)
export async function deleteTicket(ticketId) {
  await api.delete(`/tickets/${ticketId}`);
}

export default api;
