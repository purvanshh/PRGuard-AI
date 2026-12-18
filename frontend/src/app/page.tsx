import ReviewApp from "@/components/ReviewApp";
import SiteFooter from "@/components/SiteFooter";
import StorySection from "@/components/StorySection";
import { ACTIONBAR, AGENTS, CLAUDE, FAQ, HERO, NAV, PIPELINE, RESULTS, REVIEW_HEAD, STATEMENT } from "@/content/sections";

/* type: software · deal: hero centred, nav-centre, close-type, footer-statement, rhythm dark-band, buttons arrow,
   mark ring, ground painting; footer: beam wordmark (components/ui); effect painterly-landscape (the hero window's ground); moment letters-assemble
   (#statement). Palette soot-pale-lime: a terminal-black ground with one lime accent, the colour of a passing check. */
const html = (s: string) => ({ __html: s });

export default function Home() {
  return (
    <>
      <header className="nav nav--centre" dangerouslySetInnerHTML={html(NAV)} />
      <main id="top">
        <section className="hero hero--centred" data-enter aria-labelledby="hero-h" dangerouslySetInnerHTML={html(HERO)} />
        <section className="section g2m" id="agents" aria-labelledby="agents-h" dangerouslySetInnerHTML={html(AGENTS)} />
        <section className="section" id="pipeline" aria-labelledby="pipeline-h" dangerouslySetInnerHTML={html(PIPELINE)} />
        <StorySection />
        <section className="section" id="review" aria-labelledby="review-h">
          <div className="wrap">
            <div className="grid" dangerouslySetInnerHTML={html(REVIEW_HEAD)} />
            <ReviewApp />
          </div>
        </section>
        <section className="section statement" id="statement" data-moment="letters-assemble" data-moment-opts='{"to": 0.2}' aria-labelledby="statement-h" dangerouslySetInnerHTML={html(STATEMENT)} />
        <section className="section g2m" id="results" aria-labelledby="results-h" dangerouslySetInnerHTML={html(RESULTS)} />
        <section className="section g2m" id="claude" aria-labelledby="claude-h" dangerouslySetInnerHTML={html(CLAUDE)} />
        <section className="section" id="questions" aria-labelledby="questions-h" dangerouslySetInnerHTML={html(FAQ)} />
      </main>
      <SiteFooter />
      <nav className="actionbar" aria-label="Quick actions" dangerouslySetInnerHTML={html(ACTIONBAR)} />
    </>
  );
}
