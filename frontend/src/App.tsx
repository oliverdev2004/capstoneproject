import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AdminLayout } from './components/layout/AdminLayout'
import { AppLayout } from './components/layout/AppLayout'
import { DonorLayout } from './components/layout/DonorLayout'
import { HospitalLayout } from './components/layout/HospitalLayout'
import { AuthProvider } from './context/AuthContext'
import { ProtectedRoute } from './context/ProtectedRoute'
import { useAuth } from './hooks/useAuth'
import { HOME_PATH } from './lib/roles'
import { Donors } from './pages/admin/Donors'
import { Hospitals } from './pages/admin/Hospitals'
import { DonorAvailability } from './pages/donor/DonorAvailability'
import { DonorHistory } from './pages/donor/DonorHistory'
import { DonorProfile } from './pages/donor/DonorProfile'
import { Dashboard } from './pages/hospital/Dashboard'
import { PatientList } from './pages/hospital/PatientList'
import { RequestDetail } from './pages/hospital/RequestDetail'
import { RunMatching } from './pages/hospital/RunMatching'
import { DonorSignup } from './pages/public/DonorSignup'
import { Login } from './pages/public/Login'

// "/" and unknown paths send a signed-in user home and everyone else to /login.
function HomeRedirect() {
  const { user } = useAuth()
  return <Navigate to={user ? HOME_PATH[user.role] : '/login'} replace />
}

function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<Login />} />
          <Route path="/signup" element={<DonorSignup />} />

          <Route element={<AppLayout />}>
            <Route element={<ProtectedRoute roles={['donor']} />}>
              <Route path="/donor" element={<DonorLayout />}>
                <Route index element={<DonorProfile />} />
                <Route path="availability" element={<DonorAvailability />} />
                <Route path="history" element={<DonorHistory />} />
              </Route>
            </Route>
            <Route element={<ProtectedRoute roles={['hospital_staff']} />}>
              <Route path="/hospital" element={<HospitalLayout />}>
                <Route index element={<Dashboard />} />
                <Route path="patients" element={<PatientList />} />
                <Route path="matching" element={<RunMatching />} />
                <Route path="requests/:requestId" element={<RequestDetail />} />
              </Route>
            </Route>
            <Route element={<ProtectedRoute roles={['super_admin']} />}>
              <Route path={HOME_PATH.super_admin} element={<AdminLayout />}>
                <Route index element={<Hospitals />} />
                <Route path="donors" element={<Donors />} />
              </Route>
            </Route>
          </Route>

          <Route path="*" element={<HomeRedirect />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}

export default App
