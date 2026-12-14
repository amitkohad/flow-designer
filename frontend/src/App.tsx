import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
import { ApprovalsPage } from './pages/ApprovalsPage'
import { ConnectorsCatalog } from './pages/ConnectorsCatalog'
import { DesignerShell } from './pages/DesignerShell'
import { FlowsHome } from './pages/FlowsHome'
import { StubPage } from './pages/StubPage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Navigate to="/flows" replace />} />
        <Route path="flows" element={<FlowsHome />} />
        <Route path="flows/:flowId" element={<DesignerShell />} />
        <Route
          path="runs"
          element={
            <StubPage
              title="Runs"
              blurb="Temporal Visibility browser arrives with Cap #2 run detail."
            />
          }
        />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route
          path="schedules"
          element={
            <StubPage
              title="Schedules"
              blurb="Attach Temporal Schedules to published flow versions later."
            />
          }
        />
        <Route path="connectors" element={<ConnectorsCatalog />} />
        <Route path="*" element={<Navigate to="/flows" replace />} />
      </Route>
    </Routes>
  )
}
