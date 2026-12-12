type StubPageProps = {
  title: string
  blurb: string
}

export function StubPage({ title, blurb }: StubPageProps) {
  return (
    <main className="flows-home">
      <div className="flows-header">
        <div>
          <h1>{title}</h1>
          <p className="flows-lede">{blurb}</p>
        </div>
      </div>
      <p className="flows-empty">Stub surface — wired in a later story.</p>
    </main>
  )
}
