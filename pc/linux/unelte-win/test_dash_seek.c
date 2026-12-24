/* Copyright (C) 2026 moneasoftware.com and hdsatelit.com
 * SPDX-License-Identifier: GPL-2.0-only
 * Exercise the actual upstream MPD seek function on a sliding live timeline. */
#include "gstmpdclient.h"
#include <stdio.h>

GST_DEBUG_CATEGORY (gst_dash_demux_debug);

static int check(guint64 origin, guint repeat, guint64 delta, guint expected)
{
  GstMPDClient client = {0};
  GstActiveStream stream = {0};
  GstMediaSegment segment = {0};
  segment.start = origin * GST_SECOND;
  segment.duration = 10 * GST_SECOND;
  segment.repeat = repeat;
  stream.segments = g_ptr_array_new();
  g_ptr_array_add(stream.segments, &segment);
  client.active_streams = g_list_append(NULL, &stream);
  GstClockTime actual = GST_CLOCK_TIME_NONE;
  gboolean ok = gst_mpd_client_stream_seek(&client, &stream, TRUE, 0,
      segment.start + delta * GST_SECOND, &actual);
  int pass = ok && stream.segment_repeat_index == expected &&
      actual == segment.start + expected * segment.duration;
  printf("origin=%llu delta=%llu repeat=%u expected=%u actual=%u %s\n",
      (unsigned long long)origin, (unsigned long long)delta, repeat, expected,
      stream.segment_repeat_index, pass ? "PASS" : "FAIL");
  g_list_free(client.active_streams);
  g_ptr_array_unref(stream.segments);
  return pass;
}

static int live_edge(void)
{
  GstMPDClient client = {0};
  GstActiveStream stream = {0};
  GstMediaSegment segment = {0};
  client.mpd_root_node = gst_mpd_root_node_new();
  client.mpd_root_node->type = GST_MPD_FILE_TYPE_DYNAMIC;
  client.mpd_root_node->availabilityStartTime = gst_date_time_new_from_unix_epoch_utc(100000);
  segment.start = 30000 * GST_SECOND;
  segment.duration = 10 * GST_SECOND;
  stream.segments = g_ptr_array_new();
  g_ptr_array_add(stream.segments, &segment);
  client.active_streams = g_list_append(NULL, &stream);
  GDateTime *now = g_date_time_new_from_unix_utc(130020);
  gboolean ok = gst_mpd_client_seek_to_time(&client, now);
  int pass = ok && stream.segment_index == 0 && stream.segment_repeat_index == 0;
  printf("live manifest behind clock: %s\n", pass ? "PASS" : "FAIL");
  g_date_time_unref(now);
  g_list_free(client.active_streams);
  g_ptr_array_unref(stream.segments);
  gst_object_unref(client.mpd_root_node);
  return pass;
}

int main(int argc, char **argv)
{
  gst_init(&argc, &argv);
  int ok = check(0, 3, 25, 2);
  ok &= check(30000, 0, 5, 0);
  ok &= check(30000, 3, 25, 2);
  ok &= check(30000, 0, 0, 0);
  ok &= live_edge();
  return ok ? 0 : 1;
}
