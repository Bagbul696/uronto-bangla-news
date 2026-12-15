// Uronto Bangla timer: Cloudflare Cron -> GitHub repository_dispatch.
// Secrets: GITHUB_TOKEN (fine-grained PAT, contents+actions write on this repo only).
const SLOTS = { "30 2": "world", "30 7": "desher", "30 14": "world", "30 16": "desher" };
export default {
  async scheduled(event, env) {
    const d = new Date(event.scheduledTime);
    const key = `${d.getUTCMinutes()} ${d.getUTCHours()}`;
    const mode = SLOTS[key] || "shorts";
    await fetch("https://api.github.com/repos/Bagbul696/uronto-bangla-news/dispatches", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "uronto-bangla-timer",
      },
      body: JSON.stringify({ event_type: "bulletin", client_payload: { mode } }),
    });
  },
  async fetch() { return new Response("Uronto Bangla timer OK"); },
};
