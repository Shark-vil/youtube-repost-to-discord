import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app

CHANNEL = "UC" + "a" * 22
VIDEO = "abcdefghijk"


def feed(entries):
    return (f'<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015"><yt:channelId>{CHANNEL}</yt:channelId>{entries}</feed>').encode()


def entry(video):
    return f'<entry><id>yt:video:{video}</id><yt:videoId>{video}</yt:videoId><yt:channelId>{CHANNEL}</yt:channelId></entry>'


class AppTests(unittest.TestCase):
    def test_only_valid_channel_video_entries(self):
        data = feed(entry(VIDEO) + '<entry><id>post:123</id></entry>' + entry('bad'))
        self.assertEqual(app.parse_feed(data, CHANNEL), [VIDEO])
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


if __name__ == '__main__':
    unittest.main()
