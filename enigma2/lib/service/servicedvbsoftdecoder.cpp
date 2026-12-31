/* SoftCSA: the loop that feeds the hardware decoder with the stream descrambled in software. GPL-2.0-only.
 * Authors: WXbet, Betacentauri, 2026.
 * Modified by moneasoftware.com and hdsatelit.com, 2026: only the loop (see servicedvbsoftdecoder.h). */
#include <lib/service/servicedvbsoftdecoder.h>
#include <lib/dvb/csaengine.h>
#include <lib/dvb/demux.h>
#include <lib/dvb/dvb.h>
#if HDS_CALCULATOR
#include <lib/dvb/decoder.h>
#endif
#include <lib/base/eerror.h>
#include <algorithm>
#include <iterator>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <cstring>

DEFINE_REF(eDVBSoftDecoder);

int eDVBSoftDecoder::s_dvr_own_number = -1;

static int64_t softNowMs()
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (int64_t)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

eDVBSoftDecoder::eDVBSoftDecoder(eDVBServicePMTHandler& source_handler)
	: m_source_handler(source_handler)
	, m_dvr_fd(-1)
	, m_count_pid{-1, -1}
	, m_count_base{0, 0}
	, m_running(false)
	, m_stopping(false)
	, m_paused(false)
	, m_last_pts(0)
	, m_stall_count(0)
	, m_recovery_attempts(0)
	, m_stream_stalled(false)
	, m_last_health_check(0)
	, m_writer_restarts(0)
	, m_dvr_source(0)
	, m_dvr_source_first(0)
	, m_dvr_switches(0)
	, m_decoder_since(0)
	, m_dvr_switch_time(0)
{
	m_health_timer = eTimer::create(eApp);
	m_writer_restart_timer = eTimer::create(eApp);
	eDebug("[eDVBSoftDecoder] Created");
}

eDVBSoftDecoder::~eDVBSoftDecoder()
{
	stop();
	eDebug("[eDVBSoftDecoder] Destroyed");
}

void eDVBSoftDecoder::setDescrambler(ePtr<iServiceScrambled> descrambler)
{
	if ((iServiceScrambled*)m_descrambler != (iServiceScrambled*)descrambler)
		armHealthTimer(true);
	m_descrambler = descrambler;
	if (m_record)
		m_record->setDescrambler(m_descrambler);
#if HDS_CALCULATOR
	if (m_direct && m_decoder)
		static_cast<eTSMPEGDecoder*>((iTSMPEGDecoder*)m_decoder)->setHdsDescrambler(m_descrambler);
#endif
}

void eDVBSoftDecoder::setPaused(bool paused)
{
	if (paused == m_paused)
		return;
	m_paused = paused;
	armHealthTimer(false);
	if (paused)
		healthReason("paused");
	if (!m_running || m_stopping)
		return;
#if HDS_CALCULATOR
	if (m_direct)
		return;
#endif
	if (paused)
	{
		eDebug("[eDVBSoftDecoder] decoder paused: the writer stops");
		m_writer_restart_timer->stop();
		if (m_record)
		{
			m_record->stop();
			keepCountedBytes();
			m_record->setDescrambler(0);
			m_record_event_conn = 0;
			m_record = 0;
		}
	}
	else
	{
		eDebug("[eDVBSoftDecoder] decoder playing again: a new writer");
		m_stall_count = 0;
		m_stream_stalled = false;
		if (startRecorder() < 0)
			scheduleWriterRestart("resume-start-failed");
	}
}

void eDVBSoftDecoder::setDecoder(ePtr<iTSMPEGDecoder> decoder)
{
	const bool changed = (iTSMPEGDecoder*)m_decoder != (iTSMPEGDecoder*)decoder;
	/* the decoder of the loop goes (its owner drops it now, or dropped it already and this is the last reference): its
	   filters are closed without DMX_STOP while the loop may still write (iTSMPEGDecoder::freeDecoder: needed on
	   Broadcom, nothing on HiSilicon) */
	if (m_decoder && (iTSMPEGDecoder*)m_decoder != (iTSMPEGDecoder*)decoder)
		m_decoder->freeDecoder();
	m_decoder = decoder;
#if HDS_CALCULATOR
	if (m_direct && m_decoder)
		static_cast<eTSMPEGDecoder*>((iTSMPEGDecoder*)m_decoder)->setHdsDescrambler(m_descrambler);
#endif
	m_decoder_since = m_decoder ? softNowMs() : 0;
	if (changed)
		m_last_pts = 0;
	armHealthTimer(changed);
}

#if HDS_CALCULATOR
int eDVBSoftDecoder::startDirect(ePtr<iDVBDemux> &demux)
{
	m_pvr_channel = 0;
	m_decode_demux = demux;
	m_direct = true;
	m_running = true;
	m_stopping = false;
	eDebug("[eDVBSoftDecoder] no playback demux on this computer: the decoder stays on the live demux and descrambles %s", m_descrambler ? "on" : "off");
	return 0;
}
#endif

int eDVBSoftDecoder::start()
{
	if (m_running)
		return 0;

	eDebug("[eDVBSoftDecoder] Starting");

	ePtr<iDVBDemux> demux;
	if (m_source_handler.getDataDemux(demux) || !demux)
	{
		eWarning("[eDVBSoftDecoder] no data demux");
		return -1;
	}
	uint8_t data_demux_id = 0;
	demux->getCADemuxID(data_demux_id);
#if HDS_CALCULATOR
	if (static_cast<eDVBDemux*>((iDVBDemux*)demux)->hdsPlacaPC())
		return startDirect(demux);
#endif

	ePtr<eDVBResourceManager> res_mgr;
	if (eDVBResourceManager::getInstance(res_mgr) || !res_mgr)
		return -2;
	// a playback channel of our own: its demux has a dvr device (on HiSilicon the RAM port of that same demux)
	if (res_mgr->allocatePVRChannel(m_pvr_channel) || !m_pvr_channel)
	{
		eWarning("[eDVBSoftDecoder] allocatePVRChannel failed");
		return -3;
	}
	// cap 0 first: the channel keeps this demux; the decoder role asked later gets the same one
	if (m_pvr_channel->getDemux(m_decode_demux, 0) || !m_decode_demux)
	{
#if HDS_CALCULATOR
		return startDirect(demux);
#endif
		eWarning("[eDVBSoftDecoder] no playback demux");
		m_pvr_channel = 0;
		return -4;
	}
	uint8_t decode_demux_id = 0;
	m_decode_demux->getCADemuxID(decode_demux_id);
	/* SCB0112A: the source allocateDemux gave the playback demux (lib/dvb/dvb.cpp: DVR0 + N on gb7252, DVR0 elsewhere),
	   then the one that made the dvr take the loop before in this process, when it is the other one */
#if HDS_PVR_DVR_PE_DEMUX
	m_dvr_source = m_dvr_source_first = decode_demux_id;
#else
	m_dvr_source = m_dvr_source_first = 0;
#endif
	m_dvr_switches = 0;
	m_dvr_switch_time = 0;
	if (s_dvr_own_number >= 0 && decode_demux_id)
	{
		int remembered = s_dvr_own_number ? decode_demux_id : 0;
		if (remembered != m_dvr_source && setDvrSource(remembered) == 0)
			eDebug("[eDVBSoftDecoder] demux %d from DVR%d, the source that made the dvr take the loop before",
				decode_demux_id, remembered);
	}

	m_dvr_fd = m_decode_demux->openDVR(O_WRONLY | O_NONBLOCK | O_CLOEXEC);
	if (m_dvr_fd < 0)
	{
		eWarning("[eDVBSoftDecoder] cannot open the dvr of demux %d for writing (%m)", decode_demux_id);
		m_decode_demux = 0;
		m_pvr_channel = 0;
		return -5;
	}

	m_running = true;
	m_stopping = false;
	armHealthTimer(true);
	int ret = startRecorder();
	if (ret < 0)
	{
		stop();
		return ret;
	}
	eDebug("[eDVBSoftDecoder] loop running: demux %d (live) -> software %s -> dvr of demux %d", data_demux_id,
		m_descrambler ? "on" : "off", decode_demux_id);
	return 0;
}

int eDVBSoftDecoder::startRecorder()
{
	++m_record_generation;
	++m_writer_generation;
	m_writer_connection.disconnect();
	m_writer_restart_timer->stop();
	m_stall_since = -1;
	if (m_record)
	{
		m_record->stop();
		keepCountedBytes();
		m_record->setDescrambler(0);
		m_record_event_conn = 0;
		m_record = 0;
	}
	ePtr<iDVBDemux> demux;
	if (m_input_demux)
		demux = &m_input_demux->get();
	else if (m_source_handler.getDataDemux(demux) || !demux)
		return -1;
	demux->createTSRecorder(m_record);
	if (!m_record)
	{
		eWarning("[eDVBSoftDecoder] no ts recorder available");
		return -6;
	}
	if (m_record->setDvrLoop(true) < 0)
	{
		eWarning("[eDVBSoftDecoder] the recorder of this receiver cannot loop into a dvr");
		m_record = 0;
		return -9;
	}
	m_record->setTargetFD(m_dvr_fd);
	m_record->setDescrambler(m_descrambler);
	// the bitrate counting goes on in the new recorder (setCountPID)
	for (int slot = 0; slot < 2; ++slot)
		if (m_count_pid[slot] > 0)
			m_record->setCountPID(slot, m_count_pid[slot]);
	m_record->connectEvent(sigc::bind(sigc::mem_fun(*this, &eDVBSoftDecoder::recordEventFor),
		m_service_generation, m_record_generation), m_record_event_conn);
	m_pids_active.clear();
	updatePids();
	if (m_pids_active.empty())
	{
		eWarning("[eDVBSoftDecoder] no PIDs");
		return -7;
	}
	/* HDSatelit 0.7.4: room in the demux for the wait of the engine for a late key (eDVBCSAEngine::HOLD_MAX_MS): the 1 MiB
	   of eDVBTSRecorder::start is ~0.7 s of an HD channel, then packets are lost and the picture jumps forward
	   (Octagon SF8008, 11.11.2026: +3.5 s and +5.1 s after a wait of 2 s). Given before start: the HiSilicon driver
	   refuses the change while the filter runs. */
	m_record->setBufferSize(LOOP_BUFFER_SIZE);
	if (m_record->start() < 0)
	{
		eWarning("[eDVBSoftDecoder] recorder start failed");
		return -8;
	}
	if (m_input_demux)
		m_input_deadline = softNowMs() + 3000;
	return 0;
}

void eDVBSoftDecoder::recoverInput()
{
	m_input_retried = true;
	eUsePtr<iDVBChannel> channel;
	ePtr<iDVBDemux> data;
	uint8_t from = 0, to = 0;
	// The passive reader allocator reserves only an unused demux on this
	// frontend's adapter. Ordinary getDemux would share the damaged input.
	if (!m_source_handler.getChannel(channel) && channel &&
		!m_source_handler.getDataDemux(data) && data && !data->getCADemuxID(from) &&
		!static_cast<eDVBChannel*>((iDVBChannel*)channel)->getSpeechDemux(from, m_input_demux))
	{
		m_input_demux->get().getCADemuxID(to);
		eWarning("[eDVBSoftDecoder] invalid clear video PES pid=%d, moving input demux %d -> %d", m_video_pid, from, to);
		if (!startRecorder())
			return;
		eWarning("[eDVBSoftDecoder] alternate input failed to start, restoring live input");
	}
	else
		eWarning("[eDVBSoftDecoder] invalid clear video PES pid=%d, reopening live filters", m_video_pid);
	restoreInput();
}

void eDVBSoftDecoder::restoreInput()
{
	// Keep the reservation until startRecorder has stopped the previous thread.
	ePtr<eDVBAllocatedDemux> previous = m_input_demux;
	m_input_demux = 0;
	m_input_deadline = 0;
	if (startRecorder() < 0)
		scheduleWriterRestart("input-restore-failed");
}

void eDVBSoftDecoder::stop()
{
	// Invalidate first, including callbacks already copied by signal dispatch.
	++m_service_generation;
	++m_health_generation;
	++m_writer_generation;
	++m_record_generation;
	m_health_connection.disconnect();
	m_writer_connection.disconnect();
	m_health_timer->stop();
	m_writer_restart_timer->stop();
	if (!m_running)
		return;

	eDebug("[eDVBSoftDecoder] Stopping");
	m_stopping = true;
	m_health_timer->stop();
	m_writer_restart_timer->stop();
	m_writer_restarts = 0;
	// the owner released its decoder before; a reference still held here is the last one (see setDecoder)
	if (m_decoder)
		m_decoder->freeDecoder();
	m_decoder = 0;

	if (m_record)
	{
		m_record->stop();
		keepCountedBytes();
		m_record->setDescrambler(0);
		m_record_event_conn = 0;
		m_record = 0;
	}
	m_input_demux = 0;
	m_input_retried = false;
	m_input_deadline = 0;
	if (m_dvr_fd >= 0)
	{
		::close(m_dvr_fd);
		m_dvr_fd = -1;
	}
	m_decode_demux = 0;
	m_pvr_channel = 0;
#if HDS_CALCULATOR
	m_direct = false;
#endif
	m_decoder_since = 0;
	m_dvr_switches = 0;
	m_dvr_switch_time = 0;

	m_pids_active.clear();
	m_running = false;
	m_stopping = false;
	m_paused = false;
	m_last_pts = 0;
	m_stall_count = 0;
	m_stream_stalled = false;
	m_last_health_check = 0;
	eDebug("[eDVBSoftDecoder] Stop complete");
}

void eDVBSoftDecoder::recordEvent(int event)
{
	if (m_stopping)
		return;

	switch (event)
	{
	case iDVBTSRecorder::eventWriteError:
		// The record thread has exited, nothing reaches the decoder anymore
		if (m_writer_restarts < MAX_WRITER_RESTARTS)
		{
			eWarning("[eDVBSoftDecoder] TS write error - restarting writer in %dms", WRITER_RESTART_DELAY);
			scheduleWriterRestart("ts-write-error");
		}
		else
			eWarning("[eDVBSoftDecoder] TS write error - giving up after %d writer restarts", m_writer_restarts);
		break;
	case iDVBTSRecorder::eventDvrRefused:
		dvrRefused();
		break;
	case iDVBTSRecorder::eventDvrAccepted:
		dvrAccepted();
		break;
	default:
		eDebug("[eDVBSoftDecoder] Unhandled record event %d", event);
		break;
	}
}

void eDVBSoftDecoder::restartWriter()
{
	if (!m_running || m_stopping || m_paused || m_writer_restarts >= MAX_WRITER_RESTARTS)
		return;

	m_writer_restarts++;
	eWarning("[eDVBSoftDecoder] Restarting writer (%d/%d) reason=%s service=%llu recorder=%llu",
		m_writer_restarts, MAX_WRITER_RESTARTS, m_writer_reason,
		(unsigned long long)m_service_generation, (unsigned long long)m_record_generation);
	if (int ret = startRecorder(); ret < 0)
	{
		eWarning("[eDVBSoftDecoder] Writer restart failed (%d)", ret);
		if (m_writer_restarts < MAX_WRITER_RESTARTS)
			scheduleWriterRestart("writer-start-failed");
		return;
	}
	m_stall_count = 0;
	m_stream_stalled = false;
}

void eDVBSoftDecoder::healthReason(const char *reason)
{
	if (!strcmp(m_health_reason, reason))
		return;
	m_health_reason = reason;
	eDebug("[eDVBSoftDecoder] monitor reason=%s service=%llu callback=%llu recorder=%llu attempts=%d writers=%d",
		reason, (unsigned long long)m_service_generation, (unsigned long long)m_health_generation,
		(unsigned long long)m_record_generation, m_recovery_attempts, m_writer_restarts);
}

void eDVBSoftDecoder::armHealthTimer(bool new_service)
{
	const bool retry_writer = new_service && m_writer_restart_timer->isActive();
	const char *retry_reason = m_writer_reason;
	m_health_timer->stop();
	m_health_connection.disconnect();
	++m_health_generation;
	if (new_service)
	{
		++m_service_generation;
		m_recovery_attempts = 0;
		m_writer_restarts = 0;
		m_have_pts = false;
		++m_writer_generation;
		m_writer_connection.disconnect();
		m_writer_restart_timer->stop();
		if (m_record)
		{
			m_record_event_conn = 0;
			m_record->connectEvent(sigc::bind(sigc::mem_fun(*this, &eDVBSoftDecoder::recordEventFor),
				m_service_generation, m_record_generation), m_record_event_conn);
		}
	}
	m_last_health_check = -1;
	m_stall_since = -1;
	m_stall_count = 0;
	m_stream_stalled = false;
	if (m_decoder && m_running && !m_stopping && !m_paused)
	{
		m_health_connection = m_health_timer->timeout.connect(sigc::bind(
			sigc::mem_fun(*this, &eDVBSoftDecoder::healthTimeout), m_service_generation, m_health_generation));
		m_health_timer->start(500, false);
	}
	// Retire the old callback without losing an already scheduled write-error retry.
	if (retry_writer)
		scheduleWriterRestart(retry_reason);
}

void eDVBSoftDecoder::healthTimeout(uint64_t service, uint64_t callback)
{
	if (service == m_service_generation && callback == m_health_generation)
		streamHealthCheck();
}

void eDVBSoftDecoder::scheduleWriterRestart(const char *reason)
{
	if (!m_running || m_stopping || m_paused || m_writer_restarts >= MAX_WRITER_RESTARTS ||
		m_writer_restart_timer->isActive())
		return;
	m_writer_reason = reason;
	++m_writer_generation;
	m_writer_connection.disconnect();
	m_writer_connection = m_writer_restart_timer->timeout.connect(sigc::bind(
		sigc::mem_fun(*this, &eDVBSoftDecoder::writerTimeout),
		m_service_generation, m_record_generation, m_writer_generation));
	m_writer_restart_timer->start(WRITER_RESTART_DELAY, true);
}

void eDVBSoftDecoder::writerTimeout(uint64_t service, uint64_t recorder, uint64_t callback)
{
	if (service != m_service_generation || recorder != m_record_generation || callback != m_writer_generation)
		return;
	++m_writer_generation; // a copied one-shot callback can run only once
	restartWriter();
}

void eDVBSoftDecoder::recordEventFor(int event, uint64_t service, uint64_t recorder)
{
	if (m_running && !m_stopping && !m_paused && service == m_service_generation && recorder == m_record_generation)
		recordEvent(event);
}

void eDVBSoftDecoder::streamHealthCheck()
{
	if (!m_decoder || !m_running || m_stopping)
		return;
	if (m_paused)
	{
		healthReason("paused");
		return;
	}
	const int64_t started = softNowMs();
	if (m_last_health_check >= 0 && started - m_last_health_check < 500)
		return;

	// A synchronous driver read can itself block the main loop. Discard
	// the sample before it can trigger recovery or refill either budget.
	const int64_t previous = m_last_health_check >= 0 ? m_last_health_check : started;
	const int64_t maxGapMs = 2000;
	pts_t pts = 0;
	const bool samplePts = started - previous <= maxGapMs;
	const bool valid_pts = samplePts && m_decoder->getPTS(0, pts) == 0 && pts >= 0;
	const int64_t now = samplePts ? softNowMs() : started;
	if (now - previous > maxGapMs)
	{
		eDebug("[eDVBSoftDecoder] MainLoop was blocked for %lldms reason=gui-gap service=%llu callback=%llu "
			"mono_ms=%lld pts_read_ms=%lld", (long long)(now - previous),
			(unsigned long long)m_service_generation, (unsigned long long)m_health_generation,
			(long long)now, (long long)(now - started));
		healthReason("gui-gap");
		armHealthTimer(false);
		m_last_health_check = now;
		return;
	}
	m_last_health_check = started;
	// 33-bit PTS: a small forward distance across wrap is real progress;
	// a backwards discontinuity cannot refill the recovery budget.
	const uint64_t mask = (uint64_t(1) << 33) - 1;
	const uint64_t delta = (uint64_t(pts) - uint64_t(m_last_pts)) & mask;
	const bool progressed = valid_pts && m_have_pts && delta && delta < (uint64_t(1) << 32);
	const bool discontinuity = valid_pts && m_have_pts && delta >= (uint64_t(1) << 32);
	const bool first = !m_have_pts;
	if (progressed)
	{
		m_recovery_attempts = 0;
		m_writer_restarts = 0;
		m_stream_stalled = false;
		m_stall_since = -1;
	}
	if (valid_pts)
	{
		m_last_pts = pts;
		if (pts != 0 || m_have_pts)
			m_have_pts = true;
	}

	eDVBStreamHealth health;
	if (!m_record || !hdsRecorderStreamHealth(m_record, health))
	{
		m_stall_since = -1;
		healthReason("input-unavailable");
		return;
	}
	// Audio PTS may advance even when video arrives already damaged. Decide
	// from this recorder's input, independently of PTS and other services.
	if (m_descrambler && !health.waiting && m_video_pid > 0)
	{
		if (!m_input_retried && health.video_input == -m_video_pid && now - health.input_ms < 1500)
		{
			recoverInput();
			return;
		}
		if (m_input_deadline)
		{
			if (health.video_input == m_video_pid)
				m_input_deadline = 0;
			else if (now >= m_input_deadline)
			{
				eWarning("[eDVBSoftDecoder] no usable video on alternate input, restoring live input");
				restoreInput();
				return;
			}
		}
	}
	if (health.waiting || (health.wait_end_ms > 0 && now - health.wait_end_ms < HOLD_GRACE_MS))
	{
		m_stall_since = -1;
		const char *reason = health.waiting ? (health.decoder_wait ? "decoder-wait" : "cw-wait") :
			(health.decoder_wait ? "decoder-grace" : "cw-grace");
		if (strcmp(m_health_reason, reason))
			eDebug("[eDVBSoftDecoder] wait reason=%s engine=%llu duration_ms=%lld total_ms=%lld service=%llu recorder=%llu "
				"mono_ms=%lld wait_start_ms=%lld pts_read_ms=%lld",
				reason, (unsigned long long)health.engine,
				(long long)((health.waiting ? now : health.wait_end_ms) - health.wait_start_ms),
				(long long)health.wait_total_ms, (unsigned long long)m_service_generation,
				(unsigned long long)m_record_generation, (long long)now, (long long)health.wait_start_ms,
				(long long)(now - started));
		healthReason(reason);
		return;
	}
	if (!health.input_bytes || now - health.input_ms >= 1500)
	{
		m_stall_since = -1;
		healthReason("ts-absent");
		return;
	}
	if (!valid_pts)
	{
		m_stall_since = -1;
		healthReason("pts-unavailable");
		return;
	}
	if (!m_have_pts || first || discontinuity || progressed)
	{
		m_stall_since = -1;
		healthReason(progressed ? "pts-progress" : (discontinuity ? "pts-discontinuity" : "pts-startup"));
		return;
	}
	// Age input and waits at completion, but do not count time spent
	// reading this sample as additional evidence of stagnant PTS.
	if (m_stall_since < 0)
		m_stall_since = started;
	const int64_t stagnant = started - m_stall_since;
	if (m_recovery_attempts >= 5)
	{
		healthReason("recovery-exhausted");
		return;
	}
	if (stagnant < 1500)
		return;
	if (strcmp(m_health_reason, "pts-stagnant"))
		eDebug("[eDVBSoftDecoder] pts-stagnant service=%llu recorder=%llu mono_ms=%lld pts=%lld "
			"gui_interval_ms=%lld pts_read_ms=%lld ts_age_ms=%lld wait_age_ms=%lld decoder_wait=%d",
			(unsigned long long)m_service_generation, (unsigned long long)m_record_generation,
			(long long)now, (long long)pts, (long long)(started - previous), (long long)(now - started),
			(long long)(now - health.input_ms), health.wait_end_ms ? (long long)(now - health.wait_end_ms) : -1LL,
			(int)health.decoder_wait);
	m_stream_stalled = true;
	healthReason("pts-stagnant");
	if (stagnant < 3000)
		return;

	++m_recovery_attempts;
	eWarning("[eDVBSoftDecoder] recovery reason=pts-stagnant service=%llu callback=%llu recorder=%llu engine=%llu "
		"ts_bytes=%llu ts_age_ms=%lld cw_wait_total_ms=%lld stagnant_ms=%lld attempt=%d/5",
		(unsigned long long)m_service_generation, (unsigned long long)m_health_generation,
		(unsigned long long)m_record_generation, (unsigned long long)health.engine,
		(unsigned long long)health.input_bytes, (long long)(now - health.input_ms),
		(long long)health.wait_total_ms, (long long)stagnant, m_recovery_attempts);
	m_decoder->pause();
	if (m_recovery_attempts == 5 && m_writer_restarts < MAX_WRITER_RESTARTS)
	{
		++m_writer_restarts;
		if (startRecorder() < 0)
			scheduleWriterRestart("stall-writer-start-failed");
	}
	m_decoder->play();
	m_stall_since = now;
	m_stream_stalled = false;
}

int eDVBSoftDecoder::setDvrSource(int source)
{
	if (!m_decode_demux)
		return -1;
	/* every iDVBDemux is an eDVBDemux (lib/dvb/demux.h); the interface has no setSourcePVR */
	eDVBDemux *demux = static_cast<eDVBDemux*>((iDVBDemux*)m_decode_demux);
	int res = demux->setSourcePVR(source);
	if (res == 0)
		m_dvr_source = source;
	return res;
}

void eDVBSoftDecoder::dvrRefused()
{
	if (!m_running || m_stopping || m_paused || !m_decode_demux)
		return;
	int64_t now = softNowMs();
	/* the loop may start before the PMT, and a dvr may take nothing before the decoder plays from its demux: only a
	   whole refused second after the decoder came counts, and after a change, a whole second with the new source */
	if (!m_decoder || !m_decoder_since || now - m_decoder_since < DVR_REFUSED_AFTER_MS)
		return;
	if (m_dvr_switch_time && now - m_dvr_switch_time < DVR_REFUSED_AFTER_MS)
		return;
	uint8_t nr = 0;
	m_decode_demux->getCADemuxID(nr);
	if (!nr || m_dvr_switches >= 2)
	{
		if (m_dvr_switches != 3)
		{
			m_dvr_switches = 3; /* said once per loop */
			eWarning("[eDVBSoftDecoder] the dvr of demux %d takes nothing from the loop with DVR0%s: the picture of this "
				"channel cannot come from the loop on this receiver", nr, nr ? " nor with its own number" : "");
		}
		return;
	}
	int from = m_dvr_source;
	int other = from ? 0 : nr;
	int res = setDvrSource(other);
	m_dvr_switches++;
	m_dvr_switch_time = now;
	eWarning("[eDVBSoftDecoder] the dvr of demux %d took nothing with the source DVR%d: %s DVR%d (%s)", nr, from,
		m_dvr_switches == 1 ? "trying" : "back to", other, res == 0 ? "set" : "refused by the driver");
	if (res != 0 && m_dvr_switches == 1)
		m_dvr_switches = 2; /* the driver does not take the other source: nothing more to try */
}

void eDVBSoftDecoder::dvrAccepted()
{
	if (!m_decode_demux)
		return;
	uint8_t nr = 0;
	m_decode_demux->getCADemuxID(nr);
	if (m_dvr_switches == 1 && m_dvr_source != m_dvr_source_first)
	{
		s_dvr_own_number = m_dvr_source ? 1 : 0;
		eWarning("[eDVBSoftDecoder] the dvr of demux %d takes the loop now, with the source DVR%d: kept for the next "
			"channels", nr, m_dvr_source);
	}
	else
		eDebug("[eDVBSoftDecoder] the dvr of demux %d takes the loop now, with the source DVR%d (no change kept)", nr,
			m_dvr_source);
}

void eDVBSoftDecoder::keepCountedBytes()
{
	for (int slot = 0; slot < 2; ++slot)
		if (m_record && m_count_pid[slot] > 0 && m_record->getCountPID(slot) == m_count_pid[slot])
			m_count_base[slot] += m_record->getCountedBytes(slot);
}

void eDVBSoftDecoder::setCountPID(int slot, int pid)
{
	if (slot < 0 || slot > 1)
		return;
	if (pid <= 0 || pid >= 0x1fff)
		pid = -1;
	if (pid == m_count_pid[slot])
		return;
	m_count_pid[slot] = pid;
	m_count_base[slot] = 0;
	if (m_record)
		m_record->setCountPID(slot, pid);
}

bool eDVBSoftDecoder::getCountedBytes(int slot, uint64_t &bytes)
{
	bytes = 0;
	if (slot < 0 || slot > 1 || m_count_pid[slot] <= 0 || !m_record || m_record->getCountPID(slot) != m_count_pid[slot])
		return false;
	bytes = m_count_base[slot] + m_record->getCountedBytes(slot);
	return true;
}

void eDVBSoftDecoder::updatePids()
{
	if (!m_record)
		return;  // paused: the next writer takes the PIDs when it starts

	eDVBServicePMTHandler::program program;
	if (m_source_handler.getProgramInfo(program))
	{
		eDebug("[eDVBSoftDecoder] getting program info failed.");
		return;
	}

	m_video_pid = program.videoStreams.empty() ? 0 : program.videoStreams.front().pid;
	int timing_pid = -1, timing_type = -1;
	std::set<int> pids_to_record;
	pids_to_record.insert(0); // PAT
	if (program.pmtPid != -1)
		pids_to_record.insert(program.pmtPid); // PMT

	for (std::vector<eDVBServicePMTHandler::videoStream>::const_iterator i(program.videoStreams.begin());
		i != program.videoStreams.end(); ++i)
	{
		pids_to_record.insert(i->pid);
		if (timing_pid == -1)
		{
			timing_pid = i->pid;
			timing_type = i->type;
		}
	}
	for (std::vector<eDVBServicePMTHandler::audioStream>::const_iterator i(program.audioStreams.begin());
		i != program.audioStreams.end(); ++i)
	{
		pids_to_record.insert(i->pid);
		if (timing_pid == -1)
		{
			timing_pid = i->pid;
			timing_type = i->type;
		}
	}
	for (std::vector<eDVBServicePMTHandler::subtitleStream>::const_iterator i(program.subtitleStreams.begin());
		i != program.subtitleStreams.end(); ++i)
		pids_to_record.insert(i->pid);
	if (program.pcrPid >= 0 && program.pcrPid < 0x1fff)
		pids_to_record.insert(program.pcrPid);
	if (program.textPid != -1)
		pids_to_record.insert(program.textPid); // Videotext

	std::set<int> new_pids, obsolete_pids;
	std::set_difference(pids_to_record.begin(), pids_to_record.end(), m_pids_active.begin(), m_pids_active.end(),
		std::inserter(new_pids, new_pids.begin()));
	std::set_difference(m_pids_active.begin(), m_pids_active.end(), pids_to_record.begin(), pids_to_record.end(),
		std::inserter(obsolete_pids, obsolete_pids.begin()));

	for (std::set<int>::iterator i(new_pids.begin()); i != new_pids.end(); ++i)
		m_record->addPID(*i);
	for (std::set<int>::iterator i(obsolete_pids.begin()); i != obsolete_pids.end(); ++i)
		m_record->removePID(*i);

	m_pids_active = pids_to_record;
	if (timing_pid != -1)
		m_record->setTimingPID(timing_pid, timing_type);
	eDebug("[eDVBSoftDecoder] %zu PIDs in the loop (%zu new, %zu removed)", m_pids_active.size(), new_pids.size(),
		obsolete_pids.size());
}
