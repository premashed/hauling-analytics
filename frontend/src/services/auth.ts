/**
 * Сервис авторизации: хранение токенов, login, logout, refresh.
 */
import axios from 'axios'

const AUTH_API = '/api/v1/auth'

// Ключи для localStorage
const ACCESS_TOKEN_KEY = 'access_token'
const REFRESH_TOKEN_KEY = 'refresh_token'
const USER_KEY = 'user'

export interface User {
  id: number
  username: string
  is_active: boolean
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

// Хранение токенов
export const getAccessToken = (): string | null => {
  return localStorage.getItem(ACCESS_TOKEN_KEY)
}

export const getRefreshToken = (): string | null => {
  return localStorage.getItem(REFRESH_TOKEN_KEY)
}

export const setTokens = (accessToken: string, refreshToken: string): void => {
  localStorage.setItem(ACCESS_TOKEN_KEY, accessToken)
  localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken)
}

export const clearTokens = (): void => {
  localStorage.removeItem(ACCESS_TOKEN_KEY)
  localStorage.removeItem(REFRESH_TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
}

// Хранение пользователя
export const getUser = (): User | null => {
  const userJson = localStorage.getItem(USER_KEY)
  return userJson ? JSON.parse(userJson) : null
}

export const setUser = (user: User): void => {
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

// Проверка авторизации
export const isAuthenticated = (): boolean => {
  return !!getAccessToken()
}

// API методы
export const login = async (username: string, password: string): Promise<User> => {
  // OAuth2 требует form-urlencoded
  const formData = new URLSearchParams()
  formData.append('username', username)
  formData.append('password', password)

  const response = await axios.post<TokenResponse>(`${AUTH_API}/login`, formData, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  })

  setTokens(response.data.access_token, response.data.refresh_token)

  // Получаем информацию о пользователе
  const userResponse = await axios.get<User>(`${AUTH_API}/me`, {
    headers: { Authorization: `Bearer ${response.data.access_token}` },
  })

  setUser(userResponse.data)
  return userResponse.data
}

export const logout = async (): Promise<void> => {
  const refreshToken = getRefreshToken()
  if (refreshToken) {
    try {
      await axios.post(`${AUTH_API}/logout`, { refresh_token: refreshToken })
    } catch {
      // Игнорируем ошибки при logout
    }
  }
  clearTokens()
}

export const refreshTokens = async (): Promise<string | null> => {
  const refreshToken = getRefreshToken()
  if (!refreshToken) {
    return null
  }

  try {
    const response = await axios.post<TokenResponse>(`${AUTH_API}/refresh`, {
      refresh_token: refreshToken,
    })

    setTokens(response.data.access_token, response.data.refresh_token)
    return response.data.access_token
  } catch {
    clearTokens()
    return null
  }
}

// Получить текущего пользователя с сервера (обновить локальные данные)
export const fetchCurrentUser = async (): Promise<User | null> => {
  const accessToken = getAccessToken()
  if (!accessToken) {
    return null
  }

  try {
    const response = await axios.get<User>(`${AUTH_API}/me`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    })
    setUser(response.data)
    return response.data
  } catch {
    clearTokens()
    return null
  }
}
