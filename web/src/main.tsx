import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource-variable/archivo/wdth.css";
import "./styles/tokens.css";
import "./styles/app.css";
import { Link } from "./components/Link";
import { Compare } from "./screens/Compare";
import { History } from "./screens/History";
import { Hunt } from "./screens/Hunt";
import { Launch } from "./screens/Launch";
import { useRoute } from "./state/route";

function App() {
  const url = new URL(useRoute(), location.origin);
  const [, section, id] = url.pathname.split("/");
  const screen = section === "hunt" && id ? <Hunt key={id} id={id} />
    : section === "history" ? <History />
    : section === "compare" ? <Compare a={url.searchParams.get("a") ?? ""} b={url.searchParams.get("b") ?? ""} />
    : <Launch />;
  return (
    <>
      <nav aria-label="Main">
        <Link href="/" className="brand">Mission Control</Link>
        <Link href="/" aria-current={!section ? "page" : undefined}>Hunt</Link>
        <Link href="/history" aria-current={section === "history" ? "page" : undefined}>History</Link>
      </nav>
      {screen}
    </>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
