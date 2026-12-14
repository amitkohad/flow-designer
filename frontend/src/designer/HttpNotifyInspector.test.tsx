import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import {
  HttpNodeInspector,
  NotifyNodeInspector,
} from './HttpNotifyInspector'

describe('HTTP / Notify designer fields (G2)', () => {
  it('edits HTTP method, URL, retry preset, and secret-store flag', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <HttpNodeInspector
        nodeId="n-http"
        title="HTTP request"
        config={{
          method: 'GET',
          url: '',
          retry_preset: 'default',
          use_connector_secret: false,
        }}
        onChange={onChange}
        onClose={() => {}}
      />,
    )

    expect(screen.getByTestId('http-node-inspector')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('HTTP method'), 'POST')
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ method: 'POST' }),
    )

    await user.type(screen.getByLabelText('HTTP URL'), 'https://example.test')
    expect(onChange).toHaveBeenCalled()

    await user.click(screen.getByLabelText(/Use HTTP connector secret/i))
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ use_connector_secret: true }),
    )

    await user.click(screen.getByLabelText(/Aggressive/i))
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ retry_preset: 'aggressive' }),
    )
  })

  it('edits Notify channel and message fields', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(
      <NotifyNodeInspector
        nodeId="n-notify"
        title="Notify"
        config={{
          channel: 'slack',
          message: '',
          to: '',
          subject: 'Flowforge notification',
          retry_preset: 'default',
          use_connector_secret: true,
        }}
        onChange={onChange}
        onClose={() => {}}
      />,
    )

    expect(screen.getByTestId('notify-node-inspector')).toBeInTheDocument()
    await user.click(screen.getByLabelText(/^Email$/i))
    expect(onChange).toHaveBeenCalledWith(
      expect.objectContaining({ channel: 'email' }),
    )
  })
})
