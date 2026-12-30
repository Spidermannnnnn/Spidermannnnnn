export interface Drama {
  id: number;
  title: string;
  cover?: string | null;
  description?: string | null;
  price: number;
  final_video_url?: string | null;
  free_preview_sec: number;
  status: string;
  sort: number;
  tenant_id?: number | null;
  created_at?: string | null;
  purchase_count?: number;
  // 合规
  filing_no?: string | null;
  ai_generated?: boolean;
  ai_label_text?: string | null;
  asset_license?: string | null;
  compliance_note?: string | null;
  /** complete / missing_filing / missing_license / not_published */
  compliance_status?: string;
}

export interface DramaPayload {
  title: string;
  cover?: string | null;
  description?: string | null;
  price: number;
  final_video_url?: string | null;
  free_preview_sec: number;
  status: string;
  sort: number;
  tenant_id?: number | null;
  // 合规
  filing_no?: string | null;
  ai_generated?: boolean;
  ai_label_text?: string | null;
  asset_license?: string | null;
  compliance_note?: string | null;
}

export interface DramaListResult {
  list: Drama[];
  total: number;
  page: number;
  size: number;
}

export interface ComplianceSummary {
  strict_mode: boolean;
  published_total: number;
  complete_total: number;
  missing_filing_count: number;
  missing_license_count: number;
  missing_ai_label_count: number;
  missing_filing: Array<{ id: number; title: string; filing_no?: string | null }>;
  missing_license: Array<{ id: number; title: string; filing_no?: string | null }>;
  missing_ai_label: Array<{ id: number; title: string; filing_no?: string | null }>;
}
