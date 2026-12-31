/* SoftCSA: the loop that feeds the hardware decoder with the stream descrambled in software. GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modified by moneasoftware.com and hdsatelit.com, 2026: only the loop (recorder, descrambler, dvr of a playback demux,
 * the health check of the stream and the restart of the writer); the decoder itself is made by eDVBServicePlay from the
 * playback demux of the loop, so audio tracks, subtitles, teletext, video information and pause stay on its own code. */
#ifndef __dvbsoftdecoder_h
#define __dvbsoftdecoder_h

#include <lib/base/object.h>
#include <lib/base/ebase.h>
#include <lib/dvb/pmt.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/idemux.h>
#include <lib/base/hdscalculator.h>
#include <lib/service/iservicescrambled.h>
#include <sigc++/sigc++.h>
#include <set>

class eDVBAllocatedDemux;

/**
 * eDVBSoftDecoder - the descrambling loop of a live service
 *
 * Reads the scrambled TS of the service from its live (data) demux with a TS recorder, descrambles it in place
 * (the session given with setDescrambler, lib/dvb/csasession.h) and writes it into the dvr of a playback demux of its
 * own. The decoder of the service plays from that demux (getDecodeDemux). Data the dvr has no room for is dropped
 * (iDVBTSRecorder::setDvrLoop), a stalled picture is restarted (pause / play) and a writer that stopped on a write
 * error is started again.
 */
class eDVBSoftDecoder : public iObject, public sigc::trackable
{
	DECLARE_REF(eDVBSoftDecoder);

public:
	eDVBSoftDecoder(eDVBServicePMTHandler& source_handler);
	~eDVBSoftDecoder();

	// the descrambler (0: the loop only, for the loop test on a free service)
	void setDescrambler(ePtr<iServiceScrambled> descrambler);

	int start();
	void stop();
	bool isRunning() const { return m_running; }
#if HDS_CALCULATOR
	/* LNX3112A: a card of the computer (PCI, USB) has one demux and the live channel holds it: no loop there. The decoder stays on the live demux and its own
	   recorder descrambles (eHdsPcSession), with the same session, keys and wait for a late key. The virtual tuner of Windows has several and keeps the loop. */
	bool direct() const { return m_direct; }
#endif
	std::shared_ptr<HdsVorbireTs> speechAudio() { return m_record ? m_record->speechAudio() : nullptr; }

	// the playback demux fed by the loop: eDVBServicePlay takes its decoder from here
	ePtr<iDVBDemux> getDecodeDemux() { return m_decode_demux; }
	// the decoder playing from that demux, for the health check (0 before it is released)
	void setDecoder(ePtr<iTSMPEGDecoder> decoder);
	// the user paused the picture: no stall check, and the writer stops (a paused decoder takes nothing: the dvr would
	// fill and each write would wait in the driver); on play a new writer goes on with the live stream
	void setPaused(bool paused);
	// a new PMT: the PIDs of the loop again
	void updatePids();

	// the bitrate of the service (BR2, eDVBServicePlay::getLiveBitrate): the recorder of the loop counts the TS payload of
	// up to two PIDs (iDVBTSRecorder::setCountPID, slot 0 video, 1 audio). The wanted PIDs are kept here and given to every
	// new recorder of the loop (a restart of the writer, play after a pause), and the bytes of the recorders before are
	// kept, so getCountedBytes only grows while the PID stays the same. pid -1 stops a slot.
	void setCountPID(int slot, int pid);
	int getCountPID(int slot) const { return (slot == 0 || slot == 1) ? m_count_pid[slot] : -1; }
	// false while no recorder runs (paused, between two writers): nothing is counted then
	bool getCountedBytes(int slot, uint64_t &bytes);

private:
	eDVBServicePMTHandler& m_source_handler;
	ePtr<iServiceScrambled> m_descrambler;

	eUsePtr<iDVBPVRChannel> m_pvr_channel;
	ePtr<iDVBDemux> m_decode_demux;
	ePtr<iTSMPEGDecoder> m_decoder;
	ePtr<iDVBTSRecorder> m_record;
	// Only the loop reader moves. The service keeps its original PMT and CA demux.
	ePtr<eDVBAllocatedDemux> m_input_demux;
	bool m_input_retried = false;
	int64_t m_input_deadline = 0;
	int m_video_pid = 0;
	void recoverInput();
	void restoreInput();
	ePtr<eConnection> m_record_event_conn;

#if HDS_CALCULATOR
	bool m_direct = false;
	int startDirect(ePtr<iDVBDemux> &demux);
#endif
	int m_dvr_fd;
	int m_count_pid[2];		// see setCountPID
	uint64_t m_count_base[2];	// bytes counted by the recorders of the loop before the current one
	void keepCountedBytes();	// before a recorder goes: its bytes into m_count_base
	bool m_running;
	bool m_stopping;
	bool m_paused;
	std::set<int> m_pids_active;

	ePtr<eTimer> m_health_timer;
	pts_t m_last_pts;
	int m_stall_count;
	int m_recovery_attempts;
	bool m_stream_stalled;
	int64_t m_last_health_check;
	void streamHealthCheck();
	uint64_t m_service_generation = 1, m_health_generation = 0, m_record_generation = 0;
	uint64_t m_writer_generation = 0;
	sigc::connection m_health_connection, m_writer_connection;
	int64_t m_stall_since = -1;
	bool m_have_pts = false;
	const char *m_health_reason = "idle";
	void armHealthTimer(bool new_service);
	void healthTimeout(uint64_t service, uint64_t callback);
	const char *m_writer_reason = "idle";
	void scheduleWriterRestart(const char *reason);
	void writerTimeout(uint64_t service, uint64_t recorder, uint64_t callback);
	void recordEventFor(int event, uint64_t service, uint64_t recorder);
	void healthReason(const char *reason);

	// Writer restart: the record thread exits on write errors
	static const int MAX_WRITER_RESTARTS = 5;
	static const int WRITER_RESTART_DELAY = 1000;  // ms
	static const int LOOP_BUFFER_SIZE = 6 * 1024 * 1024;  // HDSatelit 0.7.4: demux buffer of the loop (startRecorder)
	static const int HOLD_GRACE_MS = 4000;  // HDSatelit 0.7.4: no stall recovery this long after a wait for a key
	ePtr<eTimer> m_writer_restart_timer;
	int m_writer_restarts;
	void restartWriter();
	void recordEvent(int event);

	/* SCB0112A (01.12.2026, Vu+ Duo 4K Lite, asistenta AS345): the dvr of the playback demux refused every write of the
	   loop (writes=0, loop_full = reads) while the keys came and the stream was descrambled; the decoder kept the last
	   picture of the channel before. On the GigaBlue gb7252 driver (DVR1, AS240) dvr<N> feeds demux<N> only with the
	   source DMX_SOURCE_DVR0 + N, and a write without that source is refused at once; the Lite is built on the same
	   platform. So when the loop reports that the dvr took nothing (eventDvrRefused, a whole second after the decoder
	   started), the other source is tried once: DVR0 <-> DVR0 + N; if that one is refused too, the first one comes back
	   and nothing more is tried on this loop. The source that made the writes go in (eventDvrAccepted) is kept for the
	   process: the next loops start with it. Only where the dvr never took anything, so a receiver whose loop works
	   never gets here; HiSilicon has its own path and never sends these events.
	   SCB0212A (02.12.2026): the cause on both boards is the dvr_source_offset of their drivers (24 on the Lite, 18 on
	   gb7252): DMX_SOURCE_DVR0 + N below it is a tuner number for them. eDVBDemux::setSourcePVR now counts the dvr from
	   that offset (lib/dvb/demux.cpp), so the first source is already taken and this change is only the last resort. */
	int m_dvr_source;          // the source of the playback demux now: 0 = DVR0, otherwise DVR0 + this number
	int m_dvr_source_first;    // the one it had at start()
	int m_dvr_switches;        // changes made on this loop
	int64_t m_decoder_since;   // monotonic ms when the decoder of the loop was given (0: none)
	int64_t m_dvr_switch_time; // monotonic ms of the last change
	static int s_dvr_own_number; // -1 unknown, 0 DVR0 works, 1 DVR0 + the number of the demux works (for the process)
	static const int DVR_REFUSED_AFTER_MS = 1000; // a whole refused second (LOOP_DROP_MS of lib/base/filepush.cpp)
	void dvrRefused();
	void dvrAccepted();
	int setDvrSource(int source);
	// a new recorder on the data demux into the dvr (start, and a restart: a stopped recorder is not started again)
	int startRecorder();
};

#endif // __dvbsoftdecoder_h
