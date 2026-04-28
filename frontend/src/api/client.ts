import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  headers: {
    'Content-Type': 'application/json',
  },
})

// Add auth token to requests
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// Handle 401 responses
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('token')
      localStorage.removeItem('user')
      api.defaults.headers.common['Authorization'] = ''
      window.dispatchEvent(new Event('auth-logout'))
    }
    return Promise.reject(error)
  }
)

// Helper to set auth token directly on axios instance
export function setAuthToken(token: string | null) {
  if (token) {
    localStorage.setItem('token', token)
    api.defaults.headers.common['Authorization'] = `Bearer ${token}`
  } else {
    localStorage.removeItem('token')
    delete api.defaults.headers.common['Authorization']
  }
}

// ============ Auth Types ============

export interface User {
  id: number
  email: string
  username: string
  is_active: boolean
  created_at: string
}

export interface LoginCredentials {
  email: string
  password: string
}

export interface RegisterData {
  email: string
  username: string
  password: string
}

export interface AuthResponse {
  access_token: string
  token_type: string
}

// ============ Prediction Types ============

export interface SitePrediction {
  position: number
  residue: string
  site_type: 'N-linked' | 'O-linked'
  probability: number
}

export interface PredictionResponse {
  prediction_id: number
  protein_length: number
  predictions: SitePrediction[]
  model_version: string
  name?: string
  sequence?: string
}

export interface PredictionSummary {
  prediction_id: number
  name?: string
  protein_length: number
  site_count: number
  model_version: string
  created_at: string
  sequence_preview: string
}

export interface StructureResponse {
  pdb_data: string | null
  error: string | null
}

export interface ProteinData {
  uniprot_id: string | null
  protein_name: string | null
  organism: string | null
  sequence: string
  known_sites: {
    position: number
    site_type: string
    glycan_composition: string | null
    source: string | null
  }[]
}

// ============ Sharing Types ============

export interface ShareRequest {
  prediction_id: number
  share_with_email: string
  can_edit?: boolean
}

export interface SharedPrediction {
  share_id: number
  prediction_id: number
  can_edit: boolean
  shared_at: string
  shared_by: {
    id: number
    username: string
    email: string
  }
  protein_length: number
  model_version: string
}

// ============ Auth API ============

export async function register(data: RegisterData): Promise<User> {
  const response = await api.post<User>('/auth/register', data)
  return response.data
}

export async function login(credentials: LoginCredentials): Promise<AuthResponse> {
  const response = await api.post<AuthResponse>('/auth/login/json', credentials)
  return response.data
}

export async function getCurrentUser(token?: string): Promise<User> {
  const headers = token ? { Authorization: `Bearer ${token}` } : undefined
  const response = await api.get<User>('/auth/me', { headers })
  return response.data
}

export async function searchUsers(query: string): Promise<User[]> {
  const response = await api.get<User[]>(`/auth/users?q=${encodeURIComponent(query)}`)
  return response.data
}

// ============ Prediction API ============

export async function predictGlycosylation(sequence: string, name?: string): Promise<PredictionResponse> {
  const response = await api.post<PredictionResponse>('/predict', { sequence, name: name || undefined })
  return response.data
}

export async function predictStructure(sequence: string): Promise<StructureResponse> {
  const response = await api.post<StructureResponse>('/predict/structure', { sequence })
  return response.data
}

export async function getProtein(uniprotId: string): Promise<ProteinData> {
  const response = await api.get<ProteinData>(`/protein/${uniprotId}`)
  return response.data
}

export async function getPrediction(predictionId: number): Promise<PredictionResponse> {
  const response = await api.get<PredictionResponse>(`/predictions/${predictionId}`)
  return response.data
}

export async function getMyPredictions(skip = 0, limit = 20): Promise<PredictionSummary[]> {
  const response = await api.get<PredictionSummary[]>(`/my-predictions?skip=${skip}&limit=${limit}`)
  return response.data
}

export async function deletePrediction(predictionId: number): Promise<void> {
  await api.delete(`/predictions/${predictionId}`)
}

// ============ Sharing API ============

export async function sharePrediction(data: ShareRequest): Promise<{ message: string }> {
  const response = await api.post<{ message: string }>('/share', data)
  return response.data
}

export async function unsharePrediction(predictionId: number, userId: number): Promise<void> {
  await api.delete(`/share/${predictionId}/${userId}`)
}

export async function getSharedWithMe(): Promise<SharedPrediction[]> {
  const response = await api.get<SharedPrediction[]>('/shared-with-me')
  return response.data
}

export interface MyShareEntry {
  share_id: number
  prediction_id: number
  can_edit: boolean
  shared_at: string
  shared_with: {
    id: number
    username: string
    email: string
  }
  protein_length: number
}

export async function getMyShares(): Promise<MyShareEntry[]> {
  const response = await api.get<MyShareEntry[]>('/my-shares')
  return response.data
}

export interface PredictionShareInfo {
  share_id: number
  user_id: number
  username: string
  email: string
  can_edit: boolean
  shared_at: string
}

export async function getPredictionShares(predictionId: number): Promise<PredictionShareInfo[]> {
  const response = await api.get<PredictionShareInfo[]>(`/prediction/${predictionId}/shares`)
  return response.data
}

export default api
