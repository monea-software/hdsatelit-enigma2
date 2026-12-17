/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#ifndef __lib_dvb_subtitle_h
#define __lib_dvb_subtitle_h

#include <lib/base/object.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/pesparse.h>
#include <lib/gdi/gpixmap.h>

typedef unsigned char __u8;

struct subtitle_clut_entry
{
	__u8 Y, Cr, Cb, T;
	__u8 valid;
};

struct subtitle_clut
{
	unsigned char clut_id;
	unsigned char CLUT_version_number;
	subtitle_clut_entry entries_2bit[4];
	subtitle_clut_entry entries_4bit[16];
	subtitle_clut_entry entries_8bit[256];
	subtitle_clut *next;
};

struct subtitle_page_region
{
	int region_id;
	int region_horizontal_address;
	int region_vertical_address;
	subtitle_page_region *next;
};

struct subtitle_region_object
{
	int object_id;
	int object_type;
	int object_provider_flag;

	int object_horizontal_position;
	int object_vertical_position;

		// not supported right now...
	int foreground_pixel_value;
	int background_pixel_value;

	subtitle_region_object *next;
};

struct subtitle_region
{
	int region_id;
	int version_number;
	int height, width;
	enum tDepth { bpp2=1, bpp4=2, bpp8=3 } depth;

	ePtr<gPixmap> buffer;

	int clut_id;

	subtitle_region_object *objects;

	subtitle_region *next;

	bool committed;
};

struct subtitle_page
{
	int page_id;
	time_t page_time_out;
	int page_version_number;
	int state;
	int pcs_size;
	subtitle_page_region *page_regions;

	subtitle_region *regions;

	subtitle_clut *cluts;

	subtitle_page *next;
};

struct bitstream
{
	__u8 *data;
	int size;
	int avail;
	int consumed;
 const __u8 *end;
 bool error;
};

struct eDVBSubtitleRegion
{
	ePtr<gPixmap> m_pixmap;
	ePoint m_position;
	eDVBSubtitleRegion &operator=(const eDVBSubtitleRegion &s)
	{
		m_pixmap = s.m_pixmap;
		m_position = s.m_position;
		return *this;
	}
};

/* Reception metadata, independent of bitmap redraws and presentation timestamps.
 * Counts describe composition references, never recognized text or its language. */
struct eDVBSubtitleObservation
{
 unsigned long long generation = 0, sequence = 0;
 long long monotonic_ms = -1;
 int pid = -1, composition = -1, ancillary = -1, page = -1;
 int regions = 0, objects = 0;
};

struct eDVBSubtitlePage
{
 eDVBSubtitleObservation m_observation;
	std::list<eDVBSubtitleRegion> m_regions;
	pts_t m_show_time = 0;
	eSize m_display_size;
};

class eDVBSubtitleParser
	:public iObject, public ePESParser, public sigc::trackable
{
	DECLARE_REF(eDVBSubtitleParser);
	subtitle_page *m_pages;
	ePtr<iDVBPESReader> m_pes_reader;
	ePtr<eConnection> m_read_connection;
	pts_t m_show_time;
	sigc::signal<void(const eDVBSubtitlePage&)> m_new_subtitle_page;
	int m_composition_page_id, m_ancillary_page_id;
	bool m_seen_eod;
	eSize m_display_size;
 unsigned long long m_observation_generation = 0, m_observation_sequence = 0;
 int m_observation_pid = -1, m_observation_pending_page = -1;
 long long m_observation_last_ms = -1, m_observation_pending_ms = -1;
 pts_t m_observation_pending_pts = -1;
 bool m_observation_clock_ok = true;
 bool m_observation_suppress = false; /* the PES being decoded deviates: drawn, not observed */
 bool m_observation_regions[256] = {};
 eDVBSubtitleObservation m_observation_ready;
 void subtitle_observe_end(int page_id);
 unsigned long long m_read_generation = 0;
 void processObservedData(const __u8 *data, int length, unsigned long long generation);
public:
 unsigned long long getObservationGeneration() const { return m_observation_generation; }
	/* demux = 0: a player that gets the PES packets itself gives them to feed(); every page of the stream is taken */
	eDVBSubtitleParser(iDVBDemux *demux);
	virtual ~eDVBSubtitleParser();
	void feed(__u8 *pkt, int len) { subtitle_process_pes(pkt, len); }
	int start(int pid, int composition_page_id, int ancillary_page_id);
	int stop();
	void connectNewPage(const sigc::slot<void(const eDVBSubtitlePage&)> &slot, ePtr<eConnection> &connection);
private:
	void subtitle_process_line(subtitle_region *region, subtitle_region_object *object, int line, __u8 *data, int len);
	int subtitle_process_pixel_data(subtitle_region *region, subtitle_region_object *object, int *linenr, int *linep, __u8 *data, int available);
	int subtitle_process_segment(__u8 *segment);
	void subtitle_process_pes(__u8 *buffer, int len);
	void subtitle_redraw_all();
	void subtitle_reset();
	void subtitle_redraw(int page_id);
	void processPESPacket(__u8 *pkt, int len) { subtitle_process_pes(pkt, len); }
};

#endif
