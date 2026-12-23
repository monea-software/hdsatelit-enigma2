/*
 * Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
 * SPDX-License-Identifier: GPL-2.0-only
 *
 * hdsegalizator.h: equalizer in processor for radio stations (Menu > Audio > Equalizer,
 * lib/python/Components/HdsEgalizator.py, web page /equalizer).
 *
 * Receiver sound card has no equalizer, so while equalizer is on, radio station audio does not pass through
 * card decoder: station audio stream is read from demuxer (PES filter, like RDS reader), decoded in processor
 * with GStreamer (MPEG audio with mpg123; AAC, and HE-AAC, with decoder existing in image, LATM via ADTS:
 * hdsegalizator_flux.h; AC-3 and E-AC-3 at radio with avdec_ac3 / avdec_eac3, only when image has them and
 * AC3 switch is not on passthrough to amplifier: setDolbyDecodat), passes through processing from hdsegalizator_dsp.h (10 bands, effect, Night, level, limiter)
 * and outputs to receiver ALSA card (libasound library loads at startup, with
 * dlopen). TV channels: image shown by card according to its clock, so processor audio follows
 * shown image PTS. On HiSilicon (there is /proc/msp/sync00) it is provided by card sync (VidLocalTime, in ms),
 * read by reader thread at 100 ms; on other cards PTS read by servicedvb at 100 ms (VIDEO_GET_PTS, ceasImagine).
 * On SF8008 VIDEO_GET_PTS it is with 0,7-1,2 s ahead of image on screen: sync never matched, dropped 3-4 times
 * per second for 8 s (audio fragments at every channel change), then switched to card. Now VIDEO_GET_PTS is
 * kept there only for comparison (state(): ceas_decodor_fata_de_placa_ms).
 * Each audio PES PTS goes through GStreamer to buffer frames, and card thread places audio with silence, drop
 * or buffer ratio (hdsegalizator_dsp.h: CeasImagine, SincronImagine). Nothing outputs until first sample
 * is decided; any silence, gap or correction passes through output ramp (RampaIesire). Only MPEG audio, AAC
 * (LATM only with LATM decoder, via aacparse) and AC-3 / E-AC-3 (ac3parse), with each PES PTS; "tv" setting stops it, "match" moves it relative to image. Without image clock in
 * SincronTv::FARA_CEAS_MS, without first audio matched in SincronTv::NEPOTRIVIT_MS or with too many large consecutive
 * corrections, audio returns to card (state(): "tv-no-clock", "tv-unfit"), in
 * silence. Startup on TV channels (0.7.5, MP2 audio appeared only at 2-3 s after channel change): card plays
 * audio from first frame, like without equalizer, and processor path starts alongside, silent (in shadow); when
 * sync decides first sample, audio from here ramps up and card thread sends MESAJ_PRELUARE, which chooses track
 * again: preiaSunetul() then returns true and card decoder receives PID -1 (Takeover in hdsegalizator_dsp.h). A
 * crash before takeover leaves card playing, without any audible change. state(): taken over 0/1. With "tv" setting
 * off, on TV channels engine reads demuxer clock once (read-only) and says in state() ("ceas_tv") if driver provides
 * it.
 *
 * Without card clock tested (/proc/msp/sync00), TV remains for testing: on first failure return is
 * announced before session cleanup, and other TV attempts stop until interface restart. Radio and HiSilicon
 * clock keep their behavior. ALSA on test TV is non-blocking, with wait limited only on output thread. Common
 * TV/web state exposes tv_de_proba and tv_oprit_pornire; user settings do not change.
 *
 * Link with playback (lib/service/servicedvb.cpp): on each main service audio track choice,
 * preiaSunetul() says if audio passes through here; then card decoder receives PID -1 (no audio), and
 * RDS, track list and PID memory remain on the true PID. Service stop calls serviciuOprit(). A change of
 * "on" setting or a processor path crash calls the re-apply function provided by service (re-choosing
 * current track), so audio passes back to card without remaining silent.
 *
 * enigma2 thread never waits: preiaSunetul() and settings only note; path startup and stop (GStreamer, ALSA,
 * demuxer) are done by "hds-egal" thread. Threads: "hds-egal" (commands, state, volume), "hds-egal-cit"
 * (demuxer or file), GStreamer thread (decoding and processing), "hds-egal-ies" (sound card). Each measures
 * its CPU time (CLOCK_THREAD_CPUTIME_ID); state() gives sum, in percentage of one core.
 *
 * Internet radio stations (lib/service/servicemp3.cpp, stream radio references): decoding is done by service
 * playbin, and its audio reaches here via sinkFlux() (appsink with F32, 48 kHz, stereo). Session has no other pipeline
 * and no reader: only Chain and card. Clock is provided by card: service GStreamer thread waits when buffer is full,
 * so network is throttled by TCP and there is no need for clock matching. preiaFlux() has same purpose as preiaSunetul();
 * "on" setting change or crash calls service re-apply, which changes sink (READY, new sink, PLAYING). A stream without
 * processor decoder (AAC, on receiver) is remembered until restart, so next time it starts directly on card.
 *
 * Test without receiver (emulator, PC): pornesteDinFisier() passes a TS file or audio stream on the same path,
 * with output to a WAV file. setIesireFlux() sends stream sessions similarly into a WAV.
 */

#ifndef __lib_service_hdsegalizator_h
#define __lib_service_hdsegalizator_h

#include <lib/python/connections.h>
#ifndef SWIG
#include <sigc++/sigc++.h>
#include <string>
#endif

#ifndef SWIG
class eHdsEgalizatorMotor;
typedef struct _GstElement GstElement;
#endif

class eHdsEgalizator
#ifndef SWIG
	: public sigc::trackable
#endif
{
	static eHdsEgalizator *instance;
#ifdef SWIG
	eHdsEgalizator();
	~eHdsEgalizator();
#endif
public:
#ifndef SWIG
	eHdsEgalizator();
	~eHdsEgalizator();
#endif
	static eHdsEgalizator *getInstance();
	/* engine, only if it already exists (without starting it): for service stopping */
	static eHdsEgalizator *existent() { return instance; }

	/* audio stream type (same number as eDVBAudio: 0 MPEG, 1 AC-3, 3 AAC in ADTS, 4 AAC in LATM, 7 E-AC-3) */
	enum { felMpeg = 0, felAc3 = 1, felAacAdts = 3, felAacLatm = 4, felEac3 = 7, felDinFisier = -1 };

	/* settings (enigma2 thread): equalizer turned on by user, band i gain (0..9) in dB, Night mode, loudness
	   matching in dB, volume applied here (0 = alone, after card; 1 = yes; 2 = no), ALSA card (default "default") */
	void setPornit(int pornit);
	void setBanda(int banda, double db);
	void setNoapte(int noapte);
	/* 0 no effect; 1..15: echo, ping-pong, rooms, modulations, stereo, radio, phone, karaoke. */
	void setEfect(int efect);
	void setNivel(double db);
	void setVolumAici(int mod);
	void setPlacaAlsa(const char *nume);
	/* TV channels: equalizer for them too (1, default) or only for radio (0); audio later (+) or earlier (-)
	   relative to image, in ms (-300..300) */
	void setTv(int da);
	void setPotrivireTv(int ms);
	/* Dolby audio (AC-3, E-AC-3): 1 = AC3 switch is not on passthrough to amplifier, so equalizer can decode it
	   in processor (when image has decoder); 0 (default) = stays on card, unchanged. Set by Python
	   (Components/HdsEgalizator.py, after HdsSunet.effective("ac3")): engine does not read /proc/stb/audio (on HiSilicon
	   reading stops core). */
	void setDolbyDecodat(int da);

	/* running service re-chooses audio track (after "on" setting change) */
	void reaplica();

	/* -> dictionary: on, state, reason, station, card, ceas_tv, ceas_imagine_sursa (card / decoder), volum_aici, tv,
	   potrivire_tv_ms and, while a session runs: codec, decoder, latm_prin_adts, sampling, channels, bitrate, debit_aprox,
	   processor, procesor_fire, tampon_ms, gaps, dropped, abatere_ppm, spectrum, castig_inainte_db, benzi_active,
	   limits, output, file, seconds, frames, at TV and sesiune_tv, sincron_tv_ms, ceas_imagine (1 ms, 90 kHz, 0 not
	   yet), ceas_decodor_fata_de_placa_ms (only on HiSilicon), taceri_tv, aruncari_tv */
	PyObject *stare();
	/* -> dictionary: gstreamer (0/1), mpeg, aac_adts, aac_latm, ac3, eac3 (decoder name or None), latm_prin_adts
	   (0/1: LATM runs through ADTS decoder), alsa (0/1) */
	PyObject *decodoare();

	/* test: file (TS with `pid`, or audio stream itself; pid -1 = first PID with audio) on same path; output is
	   WAV file `iesire` (how fast it runs) or, with output = "alsa", sound card, in real time; ->
	   0 on, otherwise reason is seen in state() */
	int pornesteDinFisier(const char *cale, int pid, const char *iesire);
	void opresteFisier();
	/* test: stream sessions write to WAV file `cale`, as fast as data comes (gap: sound card) */
	void setIesireFlux(const char *cale);
	/* 1: while a stream session runs, audio0 stays open. Default 0: at radio on DVB, with audio through processor, even card decoder does not open
	   audio0 (PID -1, lib/dvb/decoder.cpp), and ALSA runs like this. Backup, if any receiver stays silent without it. */
	void setFluxAudio0(int da);

	/* state changed (on enigma2 thread): 1 running, 2 stopped, 3 error (audio returned to card), 4 no data,
	   5 file test done, 6 TV channel: audio switched from card to equalizer */
	PSignal1<void, int> schimbare;

#ifndef SWIG
	/* True until a previous stream released ALSA and audio0, including a startup still in queue.
	   Atomic read: servicedvb defers decoder startup with timer, without waiting on enigma2 thread. */
	static bool asteaptaEliberareaFluxului();
	/* from servicedvb.cpp (thread enigma2), on each audio track selection of the main service: demux = data demultiplexer
	   number (-1 for recordings, timeshift, files), radio = service has no image. -> true when audio passes
	   through the processor (board decoder no longer starts it). On a TV channel the response is false until it takes the
	   path from the processor (board plays in the meantime), then, upon reapplication from MESAJ_PRELUARE, true. */
	bool preiaSunetul(const void *proprietar, int demux, int pid, int fel, bool radio, const sigc::slot<void()> &reaplica);
	/* TV channel of service `proprietar` on the path from the processor (and while the board is still playing, before
	   takeover): servicedvb sends the image clock (ceasImagine) */
	bool vreaCeasImagine(const void *proprietar);
	/* from servicemp3.cpp (thread enigma2), on starting a radio station on stream and on each reapplication. ->
	   true when audio passes through the processor: then the service puts sinkFlux() instead of the board sink. */
	bool preiaFlux(const void *proprietar, const std::string &adresa, const sigc::slot<void()> &reaplica,
		unsigned long long *pregatire = 0);
	/* With preparation, preiaFlux only notes the intention. FirFilm confirms after the old sink's READY.
	   The token expired by stop/other intention starts nothing; the method can come from the worker. */
	void fluxPregatit(unsigned long long pregatire);
	/* the element for playbin's "audio-sink"; NULL without GStreamer. Samples reach the stream session, whatever it may be. */
	GstElement *sinkFlux();
	/* playbin has no decoder for this address's audio; it is remembered. aac: AAC text without decoder, otherwise "not recognized" */
	void fluxFaraDecodor(const std::string &adresa, bool aac);
	/* the decoder crashed on this address, maybe just a broken piece: audio switches to the board until the station starts again */
	void fluxEroareDecodare(const std::string &adresa);
	/* what playbin found out about audio: name from tags, bitrate in kbit/s (0: unknown) */
	void fluxInfo(const std::string &codec, int kbit);
	/* main service stops */
	void serviciuOprit(const void *proprietar);
	/* main service is paused or starts again (pause() / unpause()): audio from the processor stops along with
	   the board decoder, and on start the track is selected again */
	void pauza(const void *proprietar, bool pauza);
	/* on thread enigma2, from the message pump */
	void mesaj(const int &cod);
	/* from servicedvb.cpp (thread enigma2), at ~100 ms while a TV channel's audio passes through the processor: image PTS as
	   given by the decoder (getPTS) */
	void ceasImagine(long long pts);
private:
	eHdsEgalizatorMotor *m_motor;
	sigc::slot<void()> m_reaplica;
	const void *m_proprietar;
	eHdsEgalizator(const eHdsEgalizator &);
	eHdsEgalizator &operator=(const eHdsEgalizator &);
#endif
};

#endif
