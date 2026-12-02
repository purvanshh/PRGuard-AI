import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "Privacy: PRGuard AI",
  description: "What PRGuard AI does with the pull requests and diffs you send it.",
};

export default function Privacy() {
  return (
    <main id="top" className="legal">
      <section className="section">
        <div className="wrap measure stack-4">
          <a className="link" href="/">Back to PRGuard AI</a>
          <h1>Privacy</h1>
          <p>PRGuard AI reviews the pull request link or diff you submit. This page says what happens to it.</p>
          <h2>What we receive</h2>
          <p>The link or diff you submit for a live review, and your IP address, which is used only to enforce the limit of one live review an hour. Opening a pre-run example sends nothing to the server.</p>
          <h2>Where it goes</h2>
          <p>Public pull requests are fetched from the GitHub API. The diff is sent to OpenAI, whose model writes part of the review. This server has OpenAI&rsquo;s data sharing turned on, which means OpenAI may use what is sent to it to train and improve its models.</p>
          <h2>How long we keep it</h2>
          <p>Reviews are held in the server&rsquo;s memory for one hour so the page can show them, then dropped. The server logs token counts for each review (the pull request&rsquo;s name or a hash of the pasted diff, the agent, the model and the token numbers) to keep within its daily budget; the diff itself is not stored. There are no accounts, cookies or trackers.</p>
          <h2>Private code</h2>
          <p>Only paste code you are allowed to share with OpenAI, including for model training. For sensitive code, host your own copy of PRGuard AI.</p>
        </div>
      </section>
    </main>
  );
}
