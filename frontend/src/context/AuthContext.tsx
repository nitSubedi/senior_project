import React, { createContext, useContext, useState, useEffect, useCallback } from 'react'
import { User, login as apiLogin, register as apiRegister, getCurrentUser, LoginCredentials, RegisterData, setAuthToken } from '../api/client'

interface AuthContextType {
  user: User | null
  isLoading: boolean
  isAuthenticated: boolean
  login: (credentials: LoginCredentials) => Promise<void>
  register: (data: RegisterData) => Promise<void>
  logout: () => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [isLoading, setIsLoading] = useState(true)

  const loadUser = useCallback(async () => {
    const token = localStorage.getItem('token')
    if (!token) {
      setIsLoading(false)
      return
    }

    // Set token on axios instance before making request
    setAuthToken(token)

    try {
      const userData = await getCurrentUser()
      setUser(userData)
      localStorage.setItem('user', JSON.stringify(userData))
    } catch {
      setAuthToken(null)
      localStorage.removeItem('user')
      setUser(null)
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    loadUser()

    // Listen for logout events from API interceptor
    const handleLogout = () => {
      setUser(null)
    }
    window.addEventListener('auth-logout', handleLogout)
    return () => window.removeEventListener('auth-logout', handleLogout)
  }, [loadUser])

  const login = async (credentials: LoginCredentials) => {
    const response = await apiLogin(credentials)
    const token = response.access_token

    // Get user data with token passed directly (avoids timing issues)
    const userData = await getCurrentUser(token)

    // Now store the token for future requests
    setAuthToken(token)
    setUser(userData)
    localStorage.setItem('user', JSON.stringify(userData))
  }

  const register = async (data: RegisterData) => {
    await apiRegister(data)
    // Auto-login after registration
    await login({ email: data.email, password: data.password })
  }

  const logout = () => {
    setAuthToken(null)
    localStorage.removeItem('user')
    setUser(null)
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        isLoading,
        isAuthenticated: !!user,
        login,
        register,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider')
  }
  return context
}
