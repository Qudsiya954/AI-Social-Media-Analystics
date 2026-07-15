const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {})
    },
    ...options
  });

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`;

    try {
      const errorBody = await response.json();
      message = errorBody.detail || message;
    } catch {
      // Keep the default message if the response is not JSON.
    }

    throw new Error(message);
  }

  return response.json();
}

export function checkHealth() {
  return request("/health");
}

export function getDashboardSummary() {
  return request("/api/v1/dashboard/summary");
}

export function analyzePost(payload) {
  return request("/api/v1/analyze", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function preprocessPost(payload) {
  return request("/api/v1/preprocess", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function recommendHashtags(payload) {
  return request("/api/v1/hashtags/recommend", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}
