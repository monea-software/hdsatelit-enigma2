#ifndef __volume_h
#define __volume_h

#include <lib/base/ebase.h>

class eDVBVolumecontrol
{
private:
	static eDVBVolumecontrol *instance;
	eDVBVolumecontrol();
#ifdef SWIG
	~eDVBVolumecontrol();
#endif
	int openMixer();
	void closeMixer(int fd);
	
	bool muted;
	bool pistaPlaciiTacuta;   /* equalizer for TV channels (HiSilicon): see setPistaPlaciiTacuta */
	int leftVol, rightVol;
	int moviePercent = 100;
#if defined(HAVE_DREAMBOX_MESON) || HAVE_HDS_PCDEC
	bool alsaInAsteptare;     /* Dreambox One/Two: volume has not reached ALSA "Master" yet (volume.cpp) */
#endif
	
	int checkVolume(int vol);
	
public:
	static eDVBVolumecontrol* getInstance();

	void volumeUp(int left = 5, int right = 5);
	void volumeDown(int left = 5, int right = 5);

	void setVolume(int left, int right);
	void setMoviePercent(int percent);
	void setVolume(int level) { setVolume(level, level); }

	void volumeMute();
	void volumeUnMute();	
	void volumeToggleMute();
#if defined(HAVE_HISILICON) && !defined(SWIG)
	/* Physical output state, independent of DVB track mute. -1 if missing. */
	static int iesiriHisiMute();
	static bool mixerHisiMultibox();
#endif
	/* equalizer (lib/service/servicedvb.cpp, HiSilicon only): while a TV channel's audio passes through the processor, the card
	   decoder track is silent (AUDIO_SET_MUTE), and the decoder remains on the true PID. The user's silence remains theirs: volumeUnMute
	   does not play the card track while it is silent here, and isMuted only reports the user's silence. */
	void setPistaPlaciiTacuta(bool tacuta);
#if (defined(HAVE_DREAMBOX_MESON) || HAVE_HDS_PCDEC) && !defined(SWIG)
	/* Dreambox One/Two: set volume in ALSA "Master" again if it did not arrive (lib/dvb/decoder.cpp, at audio start) */
	void reaplicaAlsa();
#endif
			
	int getVolume();
	int getMovieVolume() const { return leftVol * moviePercent / 100; }
	bool isMuted();
};

#endif //__volume_h
