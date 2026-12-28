import { Component, type ReactNode } from "react"
import { Button } from "@/components/ui/button"

/** Without this, React shows an empty panel after a mistake in our own code. */
export class Problem extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <div role="alert" className="m-4 space-y-3 rounded-xl border bg-card p-4 text-sm">
        <h1 className="text-base font-bold">CV Score stopped working</h1>
        <p>Your document was not changed. Close the CV Scorer window, open start.cmd again, then select Start again.</p>
        <Button onClick={() => location.reload()}>Start again</Button>
      </div>
    )
  }
}
