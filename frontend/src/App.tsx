import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from './components/AppShell'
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
        <Route
          path="approvals"
          element={
            <StubPage
              title="Approvals"
              blurb="Human-in-the-loop inbox stub for later Update-backed approvals."
            />
          }
        />
        <Route
          path="schedules"
          element={
            <StubPage
              title="Schedules"
              blurb="Attach Temporal Schedules to published flow versions later."
            />
          }
        />
        <Route
          path="connectors"
          element={
            <StubPage
              title="Connectors"
              blurb="HTTP and connector catalog stubs land with Cap #4."
            />
          }
        />
        <Route path="*" element={<Navigate to="/flows" replace />} />
      </Route>
    </Routes>
  )
}
