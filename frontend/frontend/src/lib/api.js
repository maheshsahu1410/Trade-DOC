import {
  clearSession,
  getAccessToken,
  getOrgId,
  getRefreshToken,
  setSession,
} from "@/lib/auth";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";

/** Auth routes that may return 401 without meaning "kick user to login". */
const PUBLIC_AUTH_PREFIXES = [
  "/api/v1/auth/login",
  "/api/v1/auth/register",
  "/api/v1/auth/forgot-password",
  "/api/v1/auth/reset-password",
  "/api/v1/auth/verify-email",
  "/api/v1/auth/resend-verification",
];

function isPublicAuthPath(path) {
  const bare = path.split("?")[0];
  return PUBLIC_AUTH_PREFIXES.some((p) => bare === p);
}

async function parseError(res) {
  const text = await res.text();
  try {
    const json = JSON.parse(text);
    if (typeof json.detail === "string") return json.detail;
    if (Array.isArray(json.detail)) {
      return json.detail.map((d) => d.msg || JSON.stringify(d)).join(", ");
    }
    return text || res.statusText;
  } catch {
    return text || res.statusText;
  }
}

let refreshPromise = null;

async function refreshAccessToken() {
  const refresh = getRefreshToken();
  if (!refresh) throw new Error("Not authenticated");
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const res = await fetch(`${API_BASE}/api/v1/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) {
        clearSession();
        throw new Error("Session expired");
      }
      const data = await res.json();
      setSession({
        access_token: data.access_token,
        refresh_token: data.refresh_token,
        org_id: getOrgId(),
      });
      return data.access_token;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

async function apiFetch(path, options = {}, retry = true) {
  const headers = new Headers(options.headers || {});
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const orgId = getOrgId();
  if (orgId) headers.set("X-Org-Id", orgId);
  if (options.body && !(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers, cache: "no-store" });
  const publicAuth = isPublicAuthPath(path);

  if (res.status === 401) {
    if (retry && !publicAuth && getRefreshToken()) {
      try {
        await refreshAccessToken();
        return apiFetch(path, options, false);
      } catch {
        clearSession();
        if (typeof window !== "undefined") window.location.assign("/login");
        throw new Error("Session expired");
      }
    }
    // Wrong password / public auth failures must not wipe an existing session or hard-redirect.
    if (!publicAuth) {
      clearSession();
      if (typeof window !== "undefined") window.location.assign("/login");
    }
    throw new Error(await parseError(res));
  }

  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  if (res.status === 204) return undefined;
  return res.json();
}

export async function register(payload) {
  const data = await apiFetch(
    "/api/v1/auth/register",
    { method: "POST", body: JSON.stringify(payload) },
    false
  );
  setSession({
    access_token: data.access_token,
    refresh_token: data.refresh_token,
    org_id: null,
  });
  return data;
}

export async function login(email, password) {
  const data = await apiFetch(
    "/api/v1/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    false
  );
  setSession({
    access_token: data.access_token,
    refresh_token: data.refresh_token,
    org_id: null,
  });
  return data;
}

export async function logout() {
  const refresh = getRefreshToken();
  try {
    if (refresh) {
      await apiFetch(
        "/api/v1/auth/logout",
        { method: "POST", body: JSON.stringify({ refresh_token: refresh }) },
        false
      );
    }
  } finally {
    clearSession();
  }
}

export async function fetchMe() {
  const me = await apiFetch("/api/v1/auth/me");
  const memberships = me.memberships || [];
  const ids = new Set(memberships.map((m) => m.organization_id));
  const current = getOrgId();
  if (memberships.length && (!current || !ids.has(current))) {
    setSession({ org_id: memberships[0].organization_id });
  }
  return me;
}

export async function forgotPassword(email) {
  return apiFetch(
    "/api/v1/auth/forgot-password",
    { method: "POST", body: JSON.stringify({ email }) },
    false
  );
}

export async function resetPassword(token, new_password) {
  return apiFetch(
    "/api/v1/auth/reset-password",
    { method: "POST", body: JSON.stringify({ token, new_password }) },
    false
  );
}

export async function keepPassword() {
  return apiFetch("/api/v1/auth/keep-password", { method: "POST", body: "{}" });
}

export async function verifyEmail(token) {
  return apiFetch(
    "/api/v1/auth/verify-email",
    { method: "POST", body: JSON.stringify({ token }) },
    false
  );
}

export async function resendVerification(email) {
  return apiFetch(
    "/api/v1/auth/resend-verification",
    { method: "POST", body: JSON.stringify({ email }) },
    false
  );
}

export async function changePassword(current_password, new_password) {
  return apiFetch("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ current_password, new_password }),
  });
}

export async function listPacks() {
  return apiFetch("/api/v1/packs");
}

export async function getPack(id) {
  return apiFetch(`/api/v1/packs/${id}`);
}

export async function uploadPack(file, options = {}) {
  const {
    domain = "electronics",
    declaredDocType = "auto",
    party = "single",
    dealId = null,
    tradeId = null,
    isClubbed = false,
  } = typeof options === "string" ? { domain: options } : options;
  const body = new FormData();
  body.append("file", file);
  body.append("domain", domain);
  body.append("declared_doc_type", declaredDocType);
  body.append("party", party);
  body.append("is_clubbed", isClubbed ? "true" : "false");
  if (dealId) body.append("deal_id", dealId);
  if (tradeId) body.append("trade_id", tradeId);
  return apiFetch(`/api/v1/packs`, {
    method: "POST",
    body,
  });
}

export async function processPack(id) {
  return apiFetch(`/api/v1/packs/${id}/process`, { method: "POST" });
}

export async function processPackSync(id) {
  return apiFetch(`/api/v1/packs/${id}/process-sync`, { method: "POST" });
}

export async function approvePack(id) {
  return apiFetch(`/api/v1/packs/${id}/approve`, {
    method: "POST",
    body: "{}",
  });
}

export async function attestPack(id) {
  return apiFetch(`/api/v1/packs/${id}/attest`, { method: "POST" });
}

export async function verifyPackOnChain(id) {
  return apiFetch(`/api/v1/packs/${id}/verify-onchain`);
}

export async function compareDealPack(id) {
  return apiFetch(`/api/v1/packs/${id}/compare`);
}

export async function getAttestationStatus() {
  return apiFetch(`/api/v1/attestation/status`);
}

export async function listTrades() {
  return apiFetch("/api/v1/trades");
}

export async function createTrade(payload) {
  return apiFetch("/api/v1/trades", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getTrade(id) {
  return apiFetch(`/api/v1/trades/${id}`);
}

export async function deleteTrade(id) {
  return apiFetch(`/api/v1/trades/${id}`, { method: "DELETE" });
}

export async function addTradeDocType(id, docType, options = {}) {
  const { label = null, uploadMode = "dual" } = options;
  return apiFetch(`/api/v1/trades/${id}/docs`, {
    method: "POST",
    body: JSON.stringify({
      doc_type: docType,
      label,
      upload_mode: uploadMode,
    }),
  });
}

export async function removeTradeDocType(id, docType) {
  return apiFetch(`/api/v1/trades/${id}/docs/${encodeURIComponent(docType)}`, {
    method: "DELETE",
  });
}

export async function runTradeDiscrepancy(id) {
  return apiFetch(`/api/v1/trades/${id}/run-discrepancy`, {
    method: "POST",
  });
}

export async function acknowledgeDiscrepancy(tradeId, discrepancyId, payload = {}) {
  return apiFetch(`/api/v1/trades/${tradeId}/discrepancies/${discrepancyId}/acknowledge`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function acknowledgeAllDiscrepancies(tradeId, payload = {}) {
  return apiFetch(`/api/v1/trades/${tradeId}/discrepancies/acknowledge-all`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function assignTrade(id, assigneeIds) {
  return apiFetch(`/api/v1/trades/${id}/assign`, {
    method: "POST",
    body: JSON.stringify({ assignee_ids: assigneeIds }),
  });
}

export async function inviteSellerBank(tradeId, payload) {
  return apiFetch(`/api/v1/trades/${tradeId}/invite-seller-bank`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function joinTradeByInvite(token) {
  return apiFetch(`/api/v1/trades/join-by-invite`, {
    method: "POST",
    body: JSON.stringify({ token }),
  });
}

export async function listIncomingTradeInvites() {
  return apiFetch("/api/v1/trades/incoming-invites");
}

export async function acceptTradeInvite(tradeId) {
  return apiFetch(`/api/v1/trades/${tradeId}/accept-invite`, {
    method: "POST",
  });
}

export async function bankApproveTrade(tradeId, payload = {}) {
  return apiFetch(`/api/v1/trades/${tradeId}/bank-approve`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function runBilateralCompare(id) {
  return apiFetch(`/api/v1/trades/${id}/bilateral-compare`, {
    method: "POST",
  });
}

export async function updateTrade(id, payload) {
  return apiFetch(`/api/v1/trades/${id}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function attestTrade(id) {
  return apiFetch(`/api/v1/trades/${id}/attest`, { method: "POST" });
}


export async function downloadTradeDiscrepancyMemo(id) {
  async function doFetch(token) {
    const headers = new Headers();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const orgId = getOrgId();
    if (orgId) headers.set("X-Org-Id", orgId);
    return fetch(`${API_BASE}/api/v1/trades/${id}/discrepancy-memo`, {
      headers,
      cache: "no-store",
    });
  }

  let res = await doFetch(getAccessToken());
  if (res.status === 401 && getRefreshToken()) {
    try {
      const next = await refreshAccessToken();
      res = await doFetch(next);
    } catch {
      clearSession();
      if (typeof window !== "undefined") window.location.assign("/login");
      throw new Error("Session expired");
    }
  }
  if (!res.ok) {
    throw new Error(await parseError(res));
  }
  const blob = await res.blob();
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = /filename="?([^"]+)"?/i.exec(disposition);
  const filename = match?.[1] || `trade_${id}_discrepancy_memo.docx`;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export async function getOrgDashboard() {
  return apiFetch("/api/v1/orgs/dashboard");
}

export async function listOrgRoles() {
  return apiFetch("/api/v1/orgs/roles");
}

export async function createOrgRole(payload) {
  return apiFetch("/api/v1/orgs/roles", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function updateOrgRole(roleId, payload) {
  return apiFetch(`/api/v1/orgs/roles/${roleId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function deleteOrgRole(roleId) {
  return apiFetch(`/api/v1/orgs/roles/${roleId}`, { method: "DELETE" });
}

export async function inviteOrgMember(payload) {
  return apiFetch("/api/v1/orgs/invite", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listOrgMembers() {
  return apiFetch("/api/v1/orgs/members");
}

export async function verifyOrgMember(userId) {
  return apiFetch(`/api/v1/orgs/members/${userId}/verify`, { method: "POST" });
}

export async function resendOrgMemberVerification(userId) {
  return apiFetch(`/api/v1/orgs/members/${userId}/resend-verification`, {
    method: "POST",
  });
}

export async function getOrgSettings() {
  return apiFetch("/api/v1/orgs/settings");
}

export async function updateOrgSettings(payload) {
  return apiFetch("/api/v1/orgs/settings", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function listBankDirectory(q = "") {
  const query = q ? `?q=${encodeURIComponent(q)}` : "";
  return apiFetch(`/api/v1/orgs/bank-directory${query}`);
}

export async function deletePack(id) {
  return apiFetch(`/api/v1/packs/${id}`, { method: "DELETE" });
}

export async function createPackShare(packId, payload) {
  return apiFetch(`/api/v1/packs/${packId}/shares`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function listPackShares(packId) {
  return apiFetch(`/api/v1/packs/${packId}/shares`);
}

export async function revokePackShare(packId, shareId) {
  return apiFetch(`/api/v1/packs/${packId}/shares/${shareId}/revoke`, {
    method: "POST",
  });
}

export async function getShareMeta(token) {
  return apiFetch(`/api/v1/shares/${encodeURIComponent(token)}`, {}, false);
}

export function shareDownloadUrl(token) {
  const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
  return `${API_BASE}/api/v1/shares/${encodeURIComponent(token)}/download`;
}

export async function verifyAttestedFile(file, { recordId = null, resultHash = null } = {}) {
  const body = new FormData();
  body.append("file", file);
  if (recordId) body.append("record_id", recordId);
  if (resultHash) body.append("result_hash", resultHash);
  return apiFetch(`/api/v1/attestation/verify-file`, { method: "POST", body }, false);
}

export async function getTradeLiveCompare(tradeId) {
  return apiFetch(`/api/v1/trades/${tradeId}/live-compare`);
}

export function getPageImageUrl(packId, pageNumber) {
  const token = getAccessToken();
  const tokenQuery = token ? `?token=${encodeURIComponent(token)}` : "";
  return `${API_BASE}/api/v1/packs/${packId}/pages/${pageNumber}/image${tokenQuery}`;
}
