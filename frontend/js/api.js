/** Fetch the plan, forwarding the page's own query string to /api/run. */
export async function fetchPlan(search = window.location.search) {
  const params = new URLSearchParams(search);
  if (!params.has("case")) params.set("case", "2");
  if (!params.has("program")) params.set("program", "clc");

  const response = await fetch(`/api/run?${params}`);
  let body = null;
  try {
    body = await response.json();
  } catch {
    // fall through to the generic error below
  }
  if (!response.ok || !body) {
    throw new Error(body?.error || `Request failed (HTTP ${response.status})`);
  }
  return body;
}
