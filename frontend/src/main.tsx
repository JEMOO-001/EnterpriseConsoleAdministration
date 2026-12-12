import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter } from 'react-router-dom'
import App from './App'
import { AuthProvider } from './features/auth/AuthProvider'
import './styles/tokens.css'
import './styles/global.css'
import './styles/auth.css'
import './styles/legacy-console.css'
import './styles/content.css'
import './styles/directory.css'
import './styles/inventory.css'
import './styles/monitoring.css'
import './styles/operations.css'
import './styles/easy.css'
import './styles/jean.css'

const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1 } } })

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
)
