import type { Metadata } from "next";
import StoryVideo from "@/components/StoryVideo";
import { NAV } from "@/content/sections";

export const metadata: Metadata = {
  title: "Story: PRGuard AI",
  description: "A 30-second look at PRGuard AI: the review app, the request behind it, and the report it returns.",
};

// The home page's nav points at in-page anchors; here they lead back to the home page.
const NAV_HERE = NAV.replace(/href="#(?!top")/g, 'href="/#').replace('class="nav__logo" href="#top"', 'class="nav__logo" href="/"');

const STEPS = [
  {
    n: "01",
    title: "The product",
    body: "Paste a GitHub pull request link or the output of git diff, then start a review. No account, ten reviews an hour.",
  },
  {
    n: "02",
    title: "Behind the request",
    body: "The API checks your rate limit, the diff size and your token allowance, then queues a job. Security, logic and style agents run in parallel, rules first and the model second. A coordinator questions their disagreements and the arbitrator merges duplicates.",
  },
  {
    n: "03",
    title: "The report",
    body: "Every finding says which agent raised it, which line it is on, and whether it came from a rule or the model and was checked against the source.",
  },
];

export default function Story() {
  return (
    <>
      <header className="nav nav--centre" dangerouslySetInnerHTML={{ __html: NAV_HERE }} />
      <main id="top" className="story">
        <section className="section">
          <div className="wrap stack-4">
            <p className="story-eyebrow">Story</p>
            <h1 className="story-h">PRGuard AI in 30 seconds</h1>
            <p className="story-lead">
              The review app, the request it sends, and the report that comes back. Built from the deployed site and the
              real request flow in the source.
            </p>
            <StoryVideo />
            <ol className="story-steps">
              {STEPS.map((s) => (
                <li key={s.n}>
                  <span className="story-steps__n">{s.n}</span>
                  <h2>{s.title}</h2>
                  <p>{s.body}</p>
                </li>
              ))}
            </ol>
            <div className="btn-row">
              <a className="btn btn--primary" href="/#review">Review a pull request</a>
              <a className="btn btn--secondary" href="https://github.com/purvanshh/PRGuard-AI">Read the source</a>
            </div>
          </div>
        </section>
      </main>
    </>
  );
}
