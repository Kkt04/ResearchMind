import axios from 'axios'

export const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8070'

const api = axios.create({
  baseURL: `${API_URL}/api`,
  headers: { 'Content-Type': 'application/json' },
  timeout: 30000,
})

// Health
export const getHealth = () => axios.get(`${API_URL}/health`, { timeout: 5000 })

// Papers & Ingestion Jobs
export const getPapers = (params = {}) => api.get('/papers/', { params })
export const getPaper = (id) => api.get(`/papers/${id}`)
export const getPaperStats = () => api.get('/papers/stats')
export const getJobs = (params = {}) => api.get('/papers/jobs', { params })
export const getJob = (jobId) => api.get(`/papers/jobs/${jobId}`)

export const uploadPdf = (formData) =>
  api.post('/papers/upload-pdf', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
export const addArxivPaper = (arxiv_id) => api.post('/papers/arxiv', { arxiv_id })
export const addTextPaper = (content, title) => api.post('/papers/text', { content, title })
export const addUrlPaper = (url, title) => api.post('/papers/url', { url, title: title || undefined })
export const deletePaper = (id) => api.delete(`/papers/${id}`)

// Query & Conversations
export const queryPapers = (query, paper_ids, mode = 'full') =>
  api.post('/query/', { query, paper_ids, mode })
export const chatMessage = (message, history, conversation_id = null, paper_ids = null, mode = 'full') =>
  api.post('/query/chat', { message, history, conversation_id, paper_ids, mode })
export const getConversations = (params = {}) => api.get('/query/conversations', { params })
export const getConversation = (id) => api.get(`/query/conversations/${id}`)
export const deleteConversation = (id) => api.delete(`/query/conversations/${id}`)

// Feedback
export const submitFeedback = (paper_id, rating, feedback) =>
  api.post('/feedback/', { paper_id, rating, feedback })

// Literature Reviews
export const generateReview = (title, focus_area, paper_ids) =>
  api.post('/generate/review', { title, focus_area, paper_ids })
export const getReviews = (params = {}) => api.get('/generate/reviews', { params })
export const getReview = (id) => api.get(`/generate/reviews/${id}`)
export const deleteReview = (id) => api.delete(`/generate/reviews/${id}`)

// Generic SSE POST streaming helper
async function postSSE(path, body, { onMeta, onToken, onDone, onError, signal }) {
  const response = await fetch(`${API_URL}/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })

  if (!response.ok) {
    let detail = `Request failed (HTTP ${response.status})`
    try {
      const errJson = await response.json()
      if (errJson?.detail) detail = errJson.detail
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail)
  }

  if (!response.body) {
    throw new Error('Streaming response body unavailable.')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const blocks = buffer.split('\n\n')
    buffer = blocks.pop() || ''

    for (const block of blocks) {
      if (!block.trim()) continue
      let eventName = 'message'
      const dataLines = []
      for (const line of block.split('\n')) {
        if (line.startsWith('event:')) {
          eventName = line.slice(6).trim()
        } else if (line.startsWith('data:')) {
          dataLines.push(line.slice(5).trim())
        }
      }
      if (!dataLines.length) continue
      const rawData = dataLines.join('\n')
      let parsed
      try {
        parsed = JSON.parse(rawData)
      } catch {
        parsed = { raw: rawData }
      }

      if (eventName === 'meta') onMeta?.(parsed)
      else if (eventName === 'token') onToken?.(parsed.token || '')
      else if (eventName === 'done') onDone?.(parsed)
      else if (eventName === 'error') onError?.(new Error(parsed.message || 'Streaming error'))
    }
  }
}

export const streamChat = (payload, handlers) => postSSE('/query/chat/stream', payload, handlers)
export const streamQuery = (payload, handlers) => postSSE('/query/stream', payload, handlers)
export const streamReview = (payload, handlers) => postSSE('/generate/review/stream', payload, handlers)

export default api
