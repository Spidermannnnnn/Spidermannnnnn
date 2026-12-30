export enum RenderTaskStatus {
  PENDING = "pending",
  RUNNING = "running",
  SUCCESS = "success",
  FAILED = "failed",
}

export interface RenderTaskItem {
  id: number
  message_id: string
  title?: string
  status: RenderTaskStatus
  progress: number
  download_url?: string
  error_msg?: string
  retry_from?: string
  retry_count: number
  created_at: string
  updated_at: string
}

export interface RenderTaskPageRes {
  items: RenderTaskItem[]
  total: number
  page: number
  page_size: number
}

