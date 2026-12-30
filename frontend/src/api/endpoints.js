// -*- 后端真路径对表 -*-
export const EP = {
  canvasSave:    () => '/api/v1/canvas',
  canvasUpdate:  (id) => `/api/v1/canvas/${id}`,
  canvasGet:     (id) => `/api/v1/canvas/${id}`,
  assetUploadAvatar: () => '/api/v1/asset/upload-avatar',
  renderSubmit:  () => '/api/v1/drama-render/create',
  renderSubmitAlt:   () => '/api/v1/drama/generate',
  sseTask:   (taskId, token) => `/task/stream/${taskId}${token ? '?token=' + encodeURIComponent(token) : ''}`,
  sseTenant: (tid, token)    => `/sse/tenant/${tid}${token ? '?token=' + encodeURIComponent(token) : ''}`,
  login: () => '/api/v1/auth/login',
}