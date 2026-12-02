import StoryVideo from "@/components/StoryVideo";

// The Story section of the home page (#story): the launch video with chapters, then the three steps it walks through.
const STEPS = [
  {
    n: "01",
    title: "The product",
    body: "Open a pre-run example, or paste a GitHub pull request link or the output of git diff for one live review an hour. No account needed.",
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

export default function StorySection() {
  return (
    <section className="section story" id="story" aria-labelledby="story-h">
      <div className="wrap stack-4">
        <p className="story-eyebrow">Story</p>
        <h2 id="story-h" className="story-h">PRGuard AI in 30 seconds</h2>
        <p className="story-lead">
          The review app, the request it sends, and the report that comes back. Built from the deployed site and the real
          request flow in the source.
        </p>
        <StoryVideo />
        <ol className="story-steps">
          {STEPS.map((s) => (
            <li key={s.n}>
              <span className="story-steps__n">{s.n}</span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
