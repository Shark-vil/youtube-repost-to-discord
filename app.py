import http.client
import json
import logging
import os
import re
import tempfile
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ATOM = "{http://www.w3.org/2005/Atom}"
YT = "{http://www.youtube.com/xml/schemas/2015}"
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}\Z")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}\Z")


class InvalidStateError(ValueError):
    pass


def parse_feed(data, channel_id):
    root = ET.fromstring(data)
    if root.tag != ATOM + "feed" or root.findtext(YT + "channelId") not in (channel_id, channel_id[2:]):
        raise ValueError("Invalid feed or channel ID")
    videos = []
    for entry in root.findall(ATOM + "entry"):
        video_id = entry.findtext(YT + "videoId", "")
        if (VIDEO_ID.fullmatch(video_id)
                and entry.findtext(YT + "channelId") == channel_id
                and entry.findtext(ATOM + "id") == "yt:video:" + video_id):
            videos.append(video_id)
    return list(dict.fromkeys(reversed(videos)))


def save_state(path, channel_id, seen):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".state-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"channel_id": channel_id, "seen": sorted(seen)}, file)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def request(url, data=None):
    headers = {"User-Agent": "youtube-discord-notifier/1.0"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=30) as response:
        return response.read()


def run_once(channel_id, webhook, message, path):
    feed = request("https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id)
    videos = parse_feed(feed, channel_id)
    if not path.exists():
        save_state(path, channel_id, set(videos))
        logging.info("Initialized with %d existing videos", len(videos))
        return
    with path.open(encoding="utf-8") as file:
        state = json.load(file)
    if not isinstance(state, dict) or state.get("channel_id") != channel_id:
        raise InvalidStateError("State does not match configured channel")
    if not isinstance(state.get("seen"), list) or not all(
        isinstance(video_id, str) and VIDEO_ID.fullmatch(video_id) for video_id in state["seen"]
    ):
        raise InvalidStateError("State contains an invalid video history")
    seen = set(state["seen"])
    for video_id in videos:
        if video_id in seen:
            continue
        content = message + "\nhttps://www.youtube.com/watch?v=" + video_id
        payload = json.dumps({"content": content, "allowed_mentions": {"parse": ["everyone"]}}).encode("utf-8")
        request(webhook + ("&" if "?" in webhook else "?") + "wait=true", payload)
        seen.add(video_id)
        save_state(path, channel_id, seen)
        logging.info("Published video %s", video_id)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    channel_id = os.environ.get("YOUTUBE_CHANNEL_ID", "")
    webhook = os.environ.get("DISCORD_WEBHOOK_URL", "")
    message = os.environ.get("MESSAGE", "@everyone New video on the channel!")
    interval = int(os.environ.get("POLL_INTERVAL_SECONDS", "600"))
    if not CHANNEL_ID.fullmatch(channel_id):
        raise ValueError("Invalid YOUTUBE_CHANNEL_ID")
    if not re.fullmatch(r"https://(?:discord.com|discordapp.com)/api/webhooks/\d+/[A-Za-z0-9._-]+", webhook):
        raise ValueError("Invalid DISCORD_WEBHOOK_URL")
    if interval < 600 or len(message) + 44 > 2000:
        raise ValueError("Interval must be at least 600 seconds and message must fit Discord's limit")
    path = Path(os.environ.get("STATE_PATH", "data/state.json"))
    delay = interval
    while True:
        try:
            run_once(channel_id, webhook, message, path)
            delay = interval
        except (OSError, ValueError, ET.ParseError, http.client.HTTPException) as error:
            # URLs can contain webhook secrets, so never log exception text.
            delay = min(delay * 2, max(interval, 3600))
            if isinstance(error, urllib.error.HTTPError) and error.code == 429:
                try:
                    delay = max(delay, float(error.headers.get("Retry-After", 0)))
                except ValueError:
                    pass
            logging.error("Check failed (%s); retrying in %.0f seconds", type(error).__name__, delay)
        time.sleep(delay)


if __name__ == "__main__":
    main()
