"""Tests for YouTube Monitor and Channel Resolver."""

import xml.etree.ElementTree as ET
from unittest.mock import MagicMock, patch

import pytest
from core.youtube_monitor import (
    YouTubeChannelResolver,
    YouTubeMonitor,
    YouTubeVideo,
    parse_iso8601_duration,
)

SAMPLE_ATOM_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:yt="http://www.youtube.com/xml/schemas/2015" xmlns:media="http://search.yahoo.com/mrss/">
  <title>Kênh Thử Nghiệm</title>
  <entry>
    <yt:videoId>test_vid_001</yt:videoId>
    <yt:channelId>UC1234567890123456789012</yt:channelId>
    <title>Video Shorts Thử Nghiệm #shorts</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=test_vid_001"/>
    <published>2026-11-13T04:00:00+00:00</published>
    <media:group>
      <media:description>Mô tả video shorts cực hay #fyp #shorts</media:description>
      <media:thumbnail url="https://i.ytimg.com/vi/test_vid_001/hqdefault.jpg"/>
    </media:group>
  </entry>
  <entry>
    <yt:videoId>test_vid_002</yt:videoId>
    <yt:channelId>UC1234567890123456789012</yt:channelId>
    <title>Video Dài 10 Phút</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=test_vid_002"/>
    <published>2026-11-12T10:00:00+00:00</published>
    <media:group>
      <media:description>Đây là video dài thường ngày.</media:description>
      <media:thumbnail url="https://i.ytimg.com/vi/test_vid_002/hqdefault.jpg"/>
    </media:group>
  </entry>
</feed>
"""


def test_parse_iso8601_duration():
    assert parse_iso8601_duration("PT55S") == 55
    assert parse_iso8601_duration("PT1M30S") == 90
    assert parse_iso8601_duration("PT1H2M3S") == 3600 + 120 + 3
    assert parse_iso8601_duration("invalid") == 0


def test_channel_resolver_clean_input():
    assert YouTubeChannelResolver.clean_input("@MrBeast/") == "@MrBeast"
    assert YouTubeChannelResolver.clean_input("  https://youtube.com/@test/  ") == "https://youtube.com/@test"


def test_channel_resolver_direct_uc():
    valid_uc = "UC" + "a" * 22
    with patch.object(YouTubeChannelResolver, "_get_title_from_rss", return_value="Kênh Test"):
        ch_id, title = YouTubeChannelResolver.resolve_channel(valid_uc)
        assert ch_id == valid_uc
        assert title == "Kênh Test"


def test_parse_rss_feed():
    monitor = YouTubeMonitor("UC1234567890123456789012", channel_name="Kênh Thử Nghiệm")

    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = SAMPLE_ATOM_FEED.encode("utf-8")

    with patch("httpx.Client.get", return_value=mock_resp):
        videos = monitor.fetch_videos_rss(limit=5)
        assert len(videos) == 2

        v1 = videos[0]
        assert v1.video_id == "test_vid_001"
        assert v1.title == "Video Shorts Thử Nghiệm #shorts"
        assert v1.url == "https://www.youtube.com/watch?v=test_vid_001"
        assert v1.is_short is True  # Contains #shorts
        assert "test_vid_001" in v1.thumbnail_url

        v2 = videos[1]
        assert v2.video_id == "test_vid_002"
        assert v2.is_short is False

