import { Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { getToken } from './api'
import Dashboard from './pages/Dashboard'
import Knowledge from './pages/Knowledge'
import Login from './pages/Login'
import Performance from './pages/Performance'
import Register from './pages/Register'
import Simulate from './pages/Simulate'
import TicketDetail from './pages/TicketDetail'
import Tickets from './pages/Tickets'

function Protected({ children }) {
  return getToken() ? children : <Navigate to="/login" replace />
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/tickets" element={<Tickets />} />
        <Route path="/tickets/:id" element={<TicketDetail />} />
        <Route path="/knowledge" element={<Knowledge />} />
        <Route path="/performance" element={<Performance />} />
        <Route path="/simulate" element={<Simulate />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  )
}
