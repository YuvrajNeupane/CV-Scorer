import { useState } from "react"

type Props = { label: string; onFile: (file: File) => Promise<void>; onError: (message: string) => void }

export function FilePicker({ label, onFile, onError }: Props) {
  const [busy, setBusy] = useState(false)
  return (
    <label className="block text-sm text-muted-foreground">
      {busy ? "Reading the file…" : `${label} (PDF, .docx or .txt)`}
      <input
        type="file"
        accept=".pdf,.docx,.txt"
        disabled={busy}
        className="mt-1.5 block w-full cursor-pointer text-sm file:mr-3 file:h-8 file:cursor-pointer file:rounded-md file:border file:border-border file:bg-background file:px-3 file:font-medium file:text-foreground"
        // Without this, choosing the same file again after editing it does nothing.
        onClick={(event) => (event.currentTarget.value = "")}
        onChange={async (event) => {
          const input = event.currentTarget
          const file = input.files?.[0]
          if (!file) return
          setBusy(true)
          try {
            await onFile(file)
          } catch (error) {
            input.value = "" // the box still has the old text, so do not show the new name
            onError((error as Error).message)
          }
          setBusy(false)
        }}
      />
    </label>
  )
}
