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
      <div role="alert" className="sheet m-4 space-y-3 p-5 text-sm">
        <h1 className="headline text-2xl">CV Scorer stopped working</h1>
        <p>Your document was not changed. Close the CV Scorer window, open start.cmd again, then select Start again.</p>
        <Button onClick={() => location.reload()}>Start again</Button>
      </div>
    )
  }
}
