import { Platform } from "react-native";
import type { Commerce, CorrectionAnalytics, Offer, OfferCorrection, OfferUpdatePayload, RuleAnalytics } from "./types";

const DEFAULT_BASE_URL =
  Platform.OS === "android" ? "http://10.0.2.2:8000" : "http://localhost:8000";

export const API_BASE_URL =
  (typeof process !== "undefined" && process.env?.EXPO_PUBLIC_API_URL) ||
  DEFAULT_BASE_URL;

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options?.headers || {}),
    },
    ...options,
  });

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;

  if (!res.ok) {
    const detail = data?.detail;
    if (typeof detail === "object" && detail?.message) {
      const fields = Array.isArray(detail.missing_fields)
        ? ` (${detail.missing_fields.join(", ")})`
        : "";
      throw new Error(`${detail.message}${fields}`);
    }
    throw new Error(
      typeof detail === "string" ? detail : `Erreur API (${res.status})`
    );
  }
  return data as T;
}

export const api = {
  health: () =>
    request<{ status: string; llm: { ollama_reachable: boolean; configured_model: string } }>(
      "/health"
    ),

  listCommerces: () => request<Commerce[]>("/commerces"),

  createCommerce: (payload: Omit<Commerce, "id">) =>
    request<Commerce>("/commerces", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  generateOffer: (payload: {
    commerce_id: number;
    user_text: string;
    ref_date?: string;
  }) =>
    request<Offer>("/offers/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listOffers: (commerceId?: number, status?: string) => {
    const params = new URLSearchParams();
    if (commerceId !== undefined) params.set("commerce_id", String(commerceId));
    if (status) params.set("status", status);
    const qs = params.toString();
    return request<Offer[]>(`/offers${qs ? `?${qs}` : ""}`);
  },

  getOffer: (id: number) => request<Offer>(`/offers/${id}`),

  getOfferCorrections: (id: number) =>
    request<OfferCorrection[]>(`/offers/${id}/corrections`),

  getCorrectionAnalytics: () => request<CorrectionAnalytics>("/analytics/corrections"),

  getRuleAnalytics: () => request<RuleAnalytics>("/analytics/rules"),

  reviewRuleCandidate: (id: number, action: "approve" | "reject" | "disable", token: string) =>
    request<{ candidate: RuleAnalytics["candidates"][number]; warning: string | null }>(
      `/rules/candidates/${id}/${action}`,
      { method: "POST", headers: { "X-ByMap-Admin-Token": token }, body: JSON.stringify({}) },
    ),

  updateOffer: (id: number, payload: OfferUpdatePayload) =>
    request<Offer>(`/offers/${id}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  deleteOffer: (id: number) =>
    request<null>(`/offers/${id}`, { method: "DELETE" }),

  approveOffer: (id: number) =>
    request<Offer>(`/offers/${id}/approve`, {
      method: "PUT",
    }),
};
