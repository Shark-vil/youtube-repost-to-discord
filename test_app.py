import http.client
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app

CHANNEL = "UC" + "a" * 22
VIDEO = "abcdefghijk"


def feed(entries, root_channel_id=CHANNEL[2:]):
    return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"><yt:channelId>{root_channel_id}</yt:channelId>{entries}</feed>').encode()


def entry(video):
    return f'<entry><id>yt:video:{video}</id><yt:videoId>{video}</yt:videoId><yt:channelId>{CHANNEL}</yt:channelId></entry>'


class AppTests(unittest.TestCase):
    def test_only_valid_channel_video_entries(self):
        data = feed(entry(VIDEO) + '<entry><id>post:123</id></entry>' + entry('bad'))
        self.assertEqual(app.parse_feed(data, CHANNEL), [VIDEO])
        self.assertEqual(app.parse_feed(feed(entry(VIDEO), CHANNEL), CHANNEL), [VIDEO])
        self.assertEqual(app.parse_feed(feed(entry(VIDEO).replace(CHANNEL, CHANNEL[2:])), CHANNEL), [])
        with self.assertRaises(ValueError):
            app.parse_feed(data, 'UC' + 'b' * 22)

    def test_initialization_and_delivery(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            with patch('app.request', return_value=feed(entry(VIDEO))) as request:
                app.run_once(CHANNEL, 'webhook', '**hello**', path)
                self.assertEqual(request.call_count, 1)
            new = '0123456789_'
            with patch('app.request', side_effect=[feed(entry(new) + entry(VIDEO)), b'{}']) as request:
                app.run_once(CHANNEL, 'webhook', '**hello**', path)
                payload = json.loads(request.call_args.args[1])
                self.assertEqual(payload['content'], '**hello**\nhttps://www.youtube.com/watch?v=' + new)
                self.assertEqual(set(json.loads(path.read_text())['seen']), {VIDEO, new})
            with patch('app.request', return_value=feed(entry(new) + entry(VIDEO))) as request:
                app.run_once(CHANNEL, 'webhook', '', path)
                self.assertEqual(request.call_count, 1)

    def test_failed_delivery_does_not_mark_seen(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            app.save_state(path, CHANNEL, set())
            with patch('app.request', side_effect=[feed(entry(VIDEO)), OSError('failed')]):
                with self.assertRaises(OSError):
                    app.run_once(CHANNEL, 'webhook', '', path)
            self.assertEqual(json.loads(path.read_text())['seen'], [])

    def test_invalid_state_stops_delivery_without_overwriting_history(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.json'
            for state in ([], {'channel_id': CHANNEL, 'seen': [{}]}):
                with self.subTest(state=state):
                    contents = json.dumps(state)
                    path.write_text(contents, encoding='utf-8')
                    with patch('app.request', return_value=feed(entry(VIDEO))) as request:
                        with self.assertRaises(app.InvalidStateError):
                            app.run_once(CHANNEL, 'webhook', '', path)
                        self.assertEqual(request.call_count, 1)
                    self.assertEqual(path.read_text(encoding='utf-8'), contents)

    def test_incomplete_http_response_retries(self):
        env = {
            'YOUTUBE_CHANNEL_ID': CHANNEL,
            'DISCORD_WEBHOOK_URL': 'https://discord.com/api/webhooks/123/fake',
        }
        with (
            patch.dict(app.os.environ, env, clear=True),
            patch('app.run_once', side_effect=[http.client.IncompleteRead(b'partial'), None]),
            patch('app.time.sleep', side_effect=[None, KeyboardInterrupt]) as sleep,
            self.assertLogs(level='ERROR'),
        ):
            with self.assertRaises(KeyboardInterrupt):
                app.main()
        self.assertEqual([call.args[0] for call in sleep.call_args_list], [1200, 600])


if __name__ == '__main__':
    unittest.main()
