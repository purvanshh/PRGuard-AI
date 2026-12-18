import BeamWordmarkFooter from "@/components/ui/beam-wordmark-footer";
import { MAIN_ACTION, REPO_URL } from "@/content/sections";

/* The page footer: the beam wordmark footer in the page's palette (soot ground, lime accent, Plex).
   Only real destinations: the repo, its licence and issues, the maker's GitHub, the page's sections. */
export default function SiteFooter() {
  return (
    <BeamWordmarkFooter
      id="contact"
      className="site-footer"
      lead={
        <div className="closing__cta close--type">
          <div className="section-head">
            <h2 id="close-h">See it review a pull request</h2>
            <p>Open a pre-run example, or run one live review an hour. No account needed.</p>
          </div>
          <a className="btn btn--primary btn--xl btn--wide" href="#review">
            {MAIN_ACTION}
            <svg className="m-arrow" viewBox="0 0 12 12" aria-hidden="true"><path className="m-arrow__stem" d="M1 6h8" /><path className="m-arrow__head" d="M4.5 2.5 8 6l-3.5 3.5" /></svg>
          </a>
        </div>
      }
      brand="PRGuard"
      company="PRGuard AI"
      year={2026}
      socials={[{ label: "GitHub", href: REPO_URL, icon: "github" }]}
      credits={[
        { lead: "Built by ", label: "Purvansh Sahu", href: "https://github.com/purvanshh" },
        { lead: "Open source under the ", label: "MIT licence", href: `${REPO_URL}/blob/main/LICENSE` },
      ]}
      columns={[
        {
          title: "Product",
          links: [
            { label: "Architecture", href: "#agents" },
            { label: "Story", href: "#story" },
            { label: "Demo", href: "#review" },
            { label: "Results", href: "#results" },
            { label: "Claude", href: "#claude" },
            { label: "Questions", href: "#questions" },
          ],
        },
        {
          title: "Project",
          links: [
            { label: "Source code", href: REPO_URL },
            { label: "Report a bug", href: `${REPO_URL}/issues` },
            { label: "Privacy", href: "/privacy/" },
          ],
        },
      ]}
      background="transparent"
      ink="#ffffff"
      muted="#9a9a9a"
      accent="#dafa9c"
      wordTop="#3d4a26"
      wordFoot="#141414"
      fontSans={'"IBM Plex Sans", system-ui, sans-serif'}
      wordWeight={500}
    />
  );
}
