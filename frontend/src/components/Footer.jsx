import { site } from '../api'
import { Logo } from './ui'


export default function Footer({ today, user }) {
  return (
    <footer className="f-foot">
      <div className="h-wrap f-grid">
        <div className="f-about">
          <Logo />
          <p>What an HDB flat is worth today, and where its price could be in ten years.</p>
          <a className="f-social" href={site.source_url} aria-label="Source code on GitHub">
            <svg width="20" height="20" viewBox="0 0 16 16" aria-hidden="true"><path fill="currentColor" d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z" /></svg>
            GitHub
          </a>
        </div>
        <nav aria-label="Product"><p>Product</p>
          {user ? <><a href="#/">Dashboard</a><a href="#/predict">Predict a flat</a><a href="#/outlook">Future outlook</a></> : <><a href="#/signup">Create a free account</a><a href="#/login">Log in</a></>}
          <a href="#/features">Features</a><a href="#/pricing">Plans and pricing</a><a href="#/terms">Terms and privacy</a>
        </nav>
        <nav aria-label="Method"><p>Method</p><a href="#/notes/testing">How predictions are tested</a><a href="#/notes/mrt">New MRT stations</a><a href="#/notes/lease">Remaining lease</a></nav>
        <nav aria-label="Project"><p>Project</p><a href={site.source_url} target="_blank" rel="noreferrer">Source code</a><a href={`${site.source_url}#data-sources`} target="_blank" rel="noreferrer">Data sources</a></nav>
      </div>
      <div className="h-wrap f-base">
        <span>© {new Date().getFullYear()} Property Insights, a final year project by FYP-26-S4-24, SIM and the University of Wollongong</span>
        <span>Indicative estimates, not a formal valuation. Prices at the {today} market level. Not affiliated with HDB, URA or LTA.</span>
      </div>
    </footer>
  )
}
