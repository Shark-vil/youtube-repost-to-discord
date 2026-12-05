# YouTube to Discord webhook notifier

Monitor one YouTube channel and post new videos, Shorts, livestreams and premieres to a Discord channel using a webhook. Community posts are excluded. No bot account, YouTube API key or third-party Python packages are needed.

## Setup

1. Install Docker and Docker Compose.
2. Find the channel's ID in YouTube's channel settings or its channel page source; it starts with `UC`. It is not the `@handle`.
3. Create a webhook in the target Discord channel's settings and copy its URL. Keep this URL secret: anyone with it can post to the channel.
4. Copy `.env.example` to `.env`, then set `YOUTUBE_CHANNEL_ID`, `DISCORD_WEBHOOK_URL`, and `MESSAGE`. Discord formatting such as `**bold**` and `*italic*` is supported. `@everyone` is enabled when included in the message, subject to Discord permissions.
5. Run `docker compose up -d --build`. View logs with `docker compose logs -f yt-to-ds` and stop with `docker compose down`.

## Use the published image

Create `.env` as described above and use this `docker-compose.yml` instead of building locally:

```yaml
services:
  yt-to-ds:
    image: ghcr.io/shark-vil/youtube-repost-to-discord:latest
    restart: unless-stopped
    env_file: .env
    volumes:
      - ./data:/data
```

Create `./data` next to the Compose file and make it writable by the container user (`nobody`). If you're switching from the named volume, copy its `state.json` into `./data` before starting the container.

Run `docker compose up -d`. To update, run `docker compose pull` followed by `docker compose up -d`. The workflow publishes on pushes to `master`; package owners may need to set the package visibility to public in GitHub package settings after the first publication.

On the first successful feed check, existing entries are saved without posting. Later entries are posted once when discovered, including scheduled streams and premieres as soon as they appear in the feed. A YouTube link is included in each message so Discord can generate its video preview; playback depends on Discord and the video's settings.

`POLL_INTERVAL_SECONDS` defaults to 600 and cannot be less than 600. YouTube can delay entries or temporarily block or fail requests. The notifier backs off after errors, but no polling interval guarantees immunity from IP limits. YouTube's feed has a limited recent history, so a long outage can cause missed uploads. It may not expose every stream or premiere at the desired time.

State is kept in `./data/state.json` for the published-image example and in the Docker volume `notifier-data` for the repository's Compose file. Keep the state file when updating or restarting. Removing it resets the initial baseline, so current feed entries will be skipped. Use separate storage for a different channel. A lost Discord response after a successful post can cause a duplicate on retry.

For a local run, set the same environment variables and run `python app.py` with Python 3.12 or later. State defaults to `data/state.json`; `STATE_PATH` changes its location. Run tests with `python -m unittest -v`.
