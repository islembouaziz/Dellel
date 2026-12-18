export interface Commerce {
  id: number;
  name: string;
  category: string;
  city: string;
}

export interface OfferTexts {
  fr: string;
  ar: string;
  derja: string;
}

export type OfferUpdatePayload = {
  title?: string | null;
  products?: string[];
  price?: number | null;
  discount?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  conditions?: string | null;
  texts?: OfferTexts;
  correction_submission?: boolean;
};

export interface CorrectionToken {
  token: string;
  start: number;
  end: number;
}

export interface CorrectionDiff {
  kind: "added" | "deleted" | "replaced" | "reordered";
  before: string;
  after: string;
}

export interface OfferCorrection {
  id: number;
  generation_id: number;
  offer_id: number;
  feedback_example_id: number | null;
  merchant_id: number;
  validation_result_id: number;
  language: "fr" | "ar" | "derja";
  derja_script: "arabic" | "latin" | "mixed" | null;
  original_text: string;
  corrected_text: string;
  original_tokens: CorrectionToken[];
  corrected_tokens: CorrectionToken[];
  token_diff: CorrectionDiff[];
  category: string;
  promotion_type: string | null;
  created_at: string;
  fact_status: "safe" | "changed" | "uncertain";
}

export interface OfferValidationResult {
  status: "passed" | "failed" | "uncertain" | "pending";
  findings: Array<Record<string, string>>;
}

export interface AlertItem {
  type: "misleading" | "missing" | "unsupported";
  message: string;
  evidence: string;
  severity: "low" | "medium" | "high";
}

export interface ValidationLog {
  id: number;
  action: "edit" | "approve";
  field: string | null;
  generated_value: string | null;
  previous_value: string | null;
  new_value: string | null;
  action_date: string;
}

export interface GenerationInfo {
  id: number;
  original_input: string;
  model_name: string;
  prompt_version: string;
  duration_s: number;
  created_at: string;
  rule_applications: RuleApplicationInfo[];
}

export interface RuleApplicationInfo {
  id: number;
  rule_candidate_id: number;
  language: "fr" | "ar" | "derja";
  start: number;
  end: number;
  before_text: string;
  after_text: string;
  outcome: "kept" | "reverted" | "skipped_protected";
  pre_rule_text: string;
  created_at: string;
}

export interface Offer {
  id: number;
  commerce_id: number;
  title: string | null;
  products: string[];
  price: number | null;
  discount: string | null;
  start_date: string | null;
  end_date: string | null;
  conditions: string | null;
  missing_fields: string[];
  status: "draft" | "approved";
  created_at: string;
  approved_at: string | null;
  texts: OfferTexts | null;
  alerts: AlertItem[];
  validation_result: OfferValidationResult | null;
  latest_generation: GenerationInfo | null;
  validation_logs: ValidationLog[];
}
