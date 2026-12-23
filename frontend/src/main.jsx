import { Component, StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/host-grotesk'
import './index.css'
import App from './App.jsx'

// If a page fails to draw, offer a way back instead of leaving a blank screen.
class Fallback extends Component {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="h-wrap" style={{ paddingTop: 80 }}>
        <h1 className="serif d2">Something went wrong on this page</h1>
        <p className="lead">Your account and saved predictions are safe.</p>
        <p style={{ marginTop: 24 }}><a className="pill dark" href="/">Start again</a></p>
      </main>
    )
  }
}

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Fallback><App /></Fallback>
  </StrictMode>,
)
