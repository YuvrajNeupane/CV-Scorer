import { createRoot } from "react-dom/client"
import { App } from "@/App"
import { Problem } from "@/Problem"
import "@/index.css"

createRoot(document.getElementById("root")!).render(<Problem><App /></Problem>)
