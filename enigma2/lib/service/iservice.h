/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_dvb_iservice_h
#define __lib_dvb_iservice_h

#include <lib/python/swig.h>
#include <lib/python/python.h>
#include <lib/base/object.h>
#include <string>
#include <connection.h>
#include <list>
#include <vector>

class eServiceEvent;

class eServiceReference
{
public:
	enum
	{
		idInvalid=-1,
		idStructure,	// service_id == 0 is root
		idDVB,
		idFile,
		idUser=0x1000,
		/* HDSatelit: the type numbers of the other services, under the names the plugins written for the common enigma2
		   plugin interface use (eServiceReference.idServiceMP3...). The numbers are those every enigma2 writes in its lists. */
		idServiceIsScrambled=0x0100,	// added to a type: the service is scrambled
		idServiceM2TS=0x0003,
		idDVBScrambled=idDVB + idServiceIsScrambled,
		idServiceMP3=0x1001,		// 4097, the streams and files played by the media player
		idServiceAirPlay=0x1009,
		idServiceXINE=0x1010,
		idServiceDAB=0x1013,
		idServiceDVD=0x1111,
		idServiceAzBox=0x1112,
		idServiceHDMIIn=0x2000
	};
	int type;

	enum
	{
		noFlags=0,			// HDSatelit: the name the plugins use for „no flag”
		isDirectory=1,		// SHOULD enter  (implies mustDescent)
		mustDescent=2,		// cannot be played directly - often used with "isDirectory" (implies canDescent)
		/*
			for example:
				normal services have none of them - they can be fed directly into the "play"-handler.
				normal directories have both of them set - you cannot play a directory directly and the UI should descent into it.
				playlists have "mustDescent", but not "isDirectory" - you don't want the user to browse inside the playlist (unless he really wants)
				services with sub-services have none of them, instead the have the "canDecsent" flag (as all of the above)
		*/
		canDescent=4,			// supports enterDirectory/leaveDirectory
		flagDirectory=isDirectory|mustDescent|canDescent,
		shouldSort=8,			// should be ASCII-sorted according to service_name. great for directories.
		hasSortKey=16,		// has a sort key in data[3]. not having a sort key implies 0.
		sort1=32,					// sort key is 1 instead of 0
		isMarker=64,			// Marker
		isGroup=128,			// is a group of services
		isNumberedMarker=256,	// a marker that counts in the numbering of the channels
		isInvisible=512		// a service or marker that a list does not show
	};
	int flags; // flags will NOT be compared.
	/* the number of the channel in the channel list (1, 2, ...), 0 when it has none: given by eDVBDB::renumberBouquet to
	   the references of the bouquets (as in OE-Alliance) and copied with the reference; the themes and plugins made for
	   OE-Alliance read it (session.CurrentService.serviceref.getChannelNum(), ServiceNumber converters). Not compared. */
	inline int getChannelNum() const { return number; }
	inline void setChannelNum(const int n) { number = n; }

	inline int getSortKey() const { return (flags & hasSortKey) ? data[3] : ((flags & sort1) ? 1 : 0); }

#ifndef SWIG
	int data[8];
	std::string path;
#endif
	std::string getPath() { return path; }
	void setPath( const std::string &n ) { path=n; }

	unsigned int getUnsignedData(unsigned int num) const
	{
		if ( num < sizeof(data)/sizeof(int) )
			return data[num];
		return 0;
	}

	int getData(unsigned int num) const
	{
		if ( num < sizeof(data)/sizeof(int) )
			return data[num];
		return 0;
	}

	void setUnsignedData(unsigned int num, unsigned int val)
	{
		if ( num < sizeof(data)/sizeof(int) )
			data[num] = val;
	}

	void setData(unsigned int num, int val)
	{
		if ( num < sizeof(data)/sizeof(int) )
			data[num] = val;
	}

// only for override service names in bouquets or to give servicerefs a name which not have a
// real existing service ( for dvb eServiceDVB )
#ifndef SWIG
	std::string name;
	/* HDSatelit: last member, so that the places of the members above stay the same (getChannelNum); every
	   constructor leaves it 0 */
	int number = 0;
#endif
	std::string getName() const { return name; }
	void setName( const std::string &n ) { name=n; }

	eServiceReference()
		: type(idInvalid), flags(0)
	{
		memset(data, 0, sizeof(data));
	}
#ifndef SWIG
	eServiceReference(int type, int flags)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
	}
	eServiceReference(int type, int flags, int data0)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
		data[0]=data0;
	}
	eServiceReference(int type, int flags, int data0, int data1)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
		data[0]=data0;
		data[1]=data1;
	}
	eServiceReference(int type, int flags, int data0, int data1, int data2)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
		data[0]=data0;
		data[1]=data1;
		data[2]=data2;
	}
	eServiceReference(int type, int flags, int data0, int data1, int data2, int data3)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
		data[0]=data0;
		data[1]=data1;
		data[2]=data2;
		data[3]=data3;
	}
	eServiceReference(int type, int flags, int data0, int data1, int data2, int data3, int data4)
		: type(type), flags(flags)
	{
		memset(data, 0, sizeof(data));
		data[0]=data0;
		data[1]=data1;
		data[2]=data2;
		data[3]=data3;
		data[4]=data4;
	}
	operator bool() const
	{
		return valid();
	}
#endif
	eServiceReference(int type, int flags, const std::string &path)
		: type(type), flags(flags), path(path)
	{
		memset(data, 0, sizeof(data));
	}
	eServiceReference(const std::string &string);
	std::string toString() const;
	std::string toCompareString() const;
	bool operator==(const eServiceReference &c) const
	{
		if (type != c.type)
			return 0;
		return (memcmp(data, c.data, sizeof(int)*8)==0) && (path == c.path);
	}
	bool operator!=(const eServiceReference &c) const
	{
		return !(*this == c);
	}
	bool operator<(const eServiceReference &c) const
	{
		if (type < c.type)
			return 1;

		if (type > c.type)
			return 0;

		int r=memcmp(data, c.data, sizeof(int)*8);
		if (r)
			return r < 0;
		return path < c.path;
	}
	
	int valid() const
	{
		return type != idInvalid;
	}
};

SWIG_ALLOW_OUTPUT_SIMPLE(eServiceReference);

extern PyObject *New_eServiceReference(const eServiceReference &ref); // defined in enigma_python.i

#ifndef SWIG
#ifdef PYTHON_REFCOUNT_DEBUG
inline ePyObject Impl_New_eServiceReference(const char* file, int line, const eServiceReference &ref)
{
	return ePyObject(New_eServiceReference(ref), file, line);
}
#define NEW_eServiceReference(ref) Impl_New_eServiceReference(__FILE__, __LINE__, ref)
#else
inline ePyObject Impl_New_eServiceReference(const eServiceReference &ref)
{
	return New_eServiceReference(ref);
}
#define NEW_eServiceReference(ref) Impl_New_eServiceReference(ref)
#endif
#endif // SWIG

typedef long long pts_t;

	/* the reason we have the servicereference as additional argument is
	   that we don't have to create one object for every entry in a possibly
	   large list, provided that no state information is nessesary to deliver
	   the required information. Anyway - ref *must* be the same as the argument
	   to the info() or getIServiceInformation call! */

	/* About the usage of SWIG_VOID:
	   SWIG_VOID(real_returntype_t) hides a return value from swig. This is used for
	   the "superflouus" RESULT return values.
	   
	   Python code has to check the returned pointer against 0. This works,
	   as all functions returning instances in smartpointers AND having a 
	   RESULT have to BOTH return non-zero AND set the pointer to zero.
	   
	   Python code thus can't check for the reason, but the reason isn't
	   user-servicable anyway. If you want to return a real reason which
	   goes beyong "it just doesn't work", use extra variables for this,
	   not the RESULT.
	   
	   Hide the result only if there is another way to check for failure! */
	   
class eServiceEvent;

SWIG_IGNORE(iStaticServiceInformation);
class iStaticServiceInformation: public iObject
{
#ifdef SWIG
	iStaticServiceInformation();
	~iStaticServiceInformation();
#endif
public:
	virtual SWIG_VOID(RESULT) getName(const eServiceReference &ref, std::string &SWIG_OUTPUT)=0;

		// doesn't need to be implemented, should return -1 then.
	virtual int getLength(const eServiceReference &ref);
	virtual SWIG_VOID(RESULT) getEvent(const eServiceReference &ref, ePtr<eServiceEvent> &SWIG_OUTPUT, time_t start_time=-1);
		// returns true when not implemented
	virtual int isPlayable(const eServiceReference &ref, const eServiceReference &ignore, bool simulate=false);

	virtual int getInfo(const eServiceReference &ref, int w);
	virtual std::string getInfoString(const eServiceReference &ref,int w);
	virtual PyObject *getInfoObject(const eServiceReference &ref, int w);

	virtual int setInfo(const eServiceReference &ref, int w, int v);
	virtual int setInfoString(const eServiceReference &ref, int w, const char *v);
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iStaticServiceInformation>, iStaticServiceInformationPtr);

class iServiceInformation_ENUMS
{
#ifdef SWIG
	iServiceInformation_ENUMS();
	~iServiceInformation_ENUMS();
#endif
public:
	enum {
		sIsCrypted, 		/* is encrypted (no indication if decrypt was possible) */
		sAspect,    		/* aspect ratio: 0=4:3, 1=16:9, 2=whatever we need */
		sFrameRate,			/* frame rate */
		sProgressive,		/* 0 = interlaced, 1 = progressive */
		sIsMultichannel, 	/* multichannel *available* (probably not selected) */

			/* "user serviceable info" - they are not reliable. Don't use them for anything except the service menu!
			   that's also the reason why they are so globally defined.
			   again - if somebody EVER tries to use this information for anything else than simply displaying it,
			   i will change this to return a user-readable text like "zero x zero three three" (and change the
			   exact spelling in every version) to stop that! */

		sVideoPID,
		sAudioPID,
		sPCRPID,
		sPMTPID,
		sTXTPID,

		sSID,
		sONID,
		sTSID,
		sNamespace,
		sProvider,

		sDescription,
		sServiceref,
		sTimeCreate, 		/* unix time or string */
		sFileSize,

		sCAIDs,
		sCAIDPIDs,
		sVideoType, 		/* MPEG2 MPEG4 */

		sTags,  			/* space seperated list of tags */

		sDVBState, 			/* states as defined in pmt handler (as events there) */

		sVideoHeight,
		sVideoWidth,

		sTransponderData, 	/* transponderdata as python dict */

		sCurrentChapter,
		sCurrentTitle,
		sTotalChapters,
		sTotalTitles,

		sTagTitle,
		sTagTitleSortname,
		sTagArtist,
		sTagArtistSortname,
		sTagAlbum,
		sTagAlbumSortname,
		sTagComposer,
		sTagDate,
		sTagGenre,
		sTagComment,
		sTagExtendedComment,
		sTagTrackNumber,
		sTagTrackCount,
		sTagAlbumVolumeNumber,
		sTagAlbumVolumeCount,
		sTagLocation,
		sTagHomepage,
		sTagDescription,
		sTagVersion,
		sTagISRC,
		sTagOrganization,
		sTagCopyright,
		sTagCopyrightURI,
		sTagContact,
		sTagLicense,
		sTagLicenseURI,
		sTagPerformer,
		sTagCodec,
		sTagVideoCodec,
		sTagAudioCodec,
		sTagBitrate,
		sTagNominalBitrate,
		sTagMinimumBitrate,
		sTagMaximumBitrate,
		sTagSerial,
		sTagEncoder,
		sTagEncoderVersion,
		sTagTrackGain,
		sTagTrackPeak,
		sTagAlbumGain,
		sTagAlbumPeak,
		sTagReferenceLevel,
		sTagLanguageCode,
		sTagImage,
		sTagPreviewImage,
		sTagAttachment,
		sTagBeatsPerMinute,
		sTagKeywords,
		sTagCRC,
		sTagChannelMode,

		sTransferBPS,

			/* added to queue, so the numbers above do not shift:
			   image range, 0 SDR, 1 HDR, 2 HDR10, 3 HLG, -1 unknown */
		sGamma,

			/* HbbTV, also at the queue: AIT PID from PMT (-1 PMT unread or program from cache, 0 without AIT HbbTV, otherwise
			   the PID) and AIT read on the played channel, as dictionary via getInfoObject (pmt.h, getHbbtvInfo) */
		sAITPID,
		sHBBTVAit,

			/* also at the queue: tracks from PMT that the kernel does not know (AV1, H.266 VVC, AVS2, AVS3,
			   data...), as text "pid:stream_type:recording" in hex, separated by comma (pmt.h, pisteNecunoscute);
			   empty when none or PMT is not read. For the message with the format name (HdsEcranNegru.py) */
		sPisteNecunoscute,
		sHBBTVUrl,
		/* Online radio: technical snapshot and passive spectrum (servicemp3); dict without address or personal tags. */
		sHdsRadioOnline,

			/* SoftCSA, at the queue: 1 when the played channel is decrypted in software (CSA-ALT, lib/dvb/csasession.h), otherwise 0 */
		sIsSoftCSA,

			/* also at the queue: measured bitrate of the played video and audio tracks, in kbit/s (0 until the first
			   measurement window ends, -1 = cannot measure: recording, stream, timeshift, channel not started, encrypted
			   channel where demux does not provide TS packets of a PID).
			   On DVB channels it is measured only while someone requests them (eDVBServicePlay::getLiveBitrate): on free
			   ones the demux PES filter, on encrypted ones the TS packets (their header is in clear), on SoftCSA in the
			   decryption loop (lib/dvb/demux.h eDVBBitrateCounter, iDVBTSRecorder::setCountPID); converter BitrateInfo
			   reads them once per second */
		sVideoBitrate,
		sAudioBitrate,

		/* Passive speech audio copy; main-loop reads, explicit release. */
		sHdsSpeechAudio,
		sHdsSpeechStop,
		/* Playback DVB observation, or None until its program/device is available.
		   Dict: adapter, demux, salt (process-wide service generation), ts (0=PES, 1=TS),
		   pid (selected audio PID, -1 until a track is selected).
		   No tuning, decoder commands or source changes. Main-loop access only. */
		sHdsSpeechDvb,
		/* Same generation for live, files and timeshift; invalidated on stop/PMT/seek. */
		sHdsSpeechEpoch,

		/* also at the queue: audio of the played service given to another program, for setQpipMode(value, audio) of
		   external audio plugins (lib/python/HdsEnigmaCompat.py). getInfoObject(sHdsServiceAudioOff): board decoder
		   runs out of audio PID (audio0 closes) and equalizer leaves its ALSA, image and timeshift continue, over PMT
		   replays, until getInfoObject(sHdsServiceAudioOn) (previous track back) or until zap. Response: True for DVB
		   service, None for others. getInfo(sHdsServiceAudio): 1 audio is the service's, 0 given to another, -1
		   service does not know */
		sHdsServiceAudio,
		sHdsServiceAudioOff,
		sHdsServiceAudioOn,

		/* Explicit reserved capture; separate from passive playback observation. */
		sHdsSpeechCapture,
		/* (connection epoch, bytes received, TS bytes served, queued socket bytes). */
		sHdsHttpReception,
		/* Current SDT confirms the service during a missing PAT entry. */
		sHdsSidInSdt,
		/* Live data (adapter, demux) for a missing PAT entry, even without a PMT. */
		sHdsZapDemux,
		/* Explicit recovery commands for a stopped live hardware decoder. */
		sHdsReapplyVideo,
		sHdsReapplyAudio,
		/* Live TSID from a complete current PAT missing the selected SID, or -1. */
		sHdsPatTsid,
		/* 1 while the picture of a live channel plays behind and its subtitles are read at the live end. */
		sHdsSubtitlesAhead,

		sUser = 0x100
	};
	enum {
		resNA = -1,
		resIsString = -2,
		resIsPyObject = -3
	};
};

/* some words to structs like struct iServiceInformation_ENUMS
For some classes we need in python just the SmartPointer Variants.
So we prevent building wrapper classes for the non smart pointer classes with the SWIG_IGNORE makro.
But now we have the problem that swig do not export enums for smart pointer classes (i dont know why).
So we move all enum's to own classes (with _ENUMS as name ending) and let our real
class inherit from the *_ENUMS class. This *_ENUMS classes are normally exportet via swig to python.
But in the python code we doesn't like to write iServiceInformation_ENUMS.sVideoType....
we like to write iServiceInformation.sVideoType.
So until swig have no Solution for this Problem we call in lib/python/Makefile.am a python script named
enigma_py_patcher.py to remove the "_ENUMS" strings in enigma.py at all needed locations. */

class iDVBTransponderData: public iObject
{
public:
	virtual int getInversion() = 0;
	virtual unsigned int getFrequency() = 0;
	virtual unsigned int getSymbolRate() = 0;
	virtual int getPolarisation() = 0;
	virtual int getFec() = 0;
	virtual int getModulation() = 0;
	virtual int getSystem() = 0;
	virtual int getRollOff() = 0;
	virtual int getPilot() = 0;
};

SWIG_IGNORE(iServiceInformation);
class iServiceInformation: public iServiceInformation_ENUMS, public iObject
{
#ifdef SWIG
	iServiceInformation();
	~iServiceInformation();
#endif
public:
	virtual SWIG_VOID(RESULT) getName(std::string &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) getEvent(ePtr<eServiceEvent> &SWIG_OUTPUT, int nownext);

	virtual int getInfo(int w);
	virtual std::string getInfoString(int w);
	virtual PyObject *getInfoObject(int w);

	virtual int setInfo(int w, int v);
	virtual int setInfoString(int w, const char *v);

	virtual ePtr<iDVBTransponderData> getTransponderData();
	virtual void getCaIds(std::vector<int> &caids, std::vector<int> &ecmpids, std::vector<std::string> &ecmdatabytes);
	virtual long long getFileSize();
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iServiceInformation>, iServiceInformationPtr);

class iFrontendInformation_ENUMS
{
#ifdef SWIG
	iFrontendInformation_ENUMS();
	~iFrontendInformation_ENUMS();
#endif
public:
	enum {
		bitErrorRate,
		signalPower,
		signalQuality,
		lockState,
		syncState,
		frontendNumber,
		signalQualitydB,
	};
};

SWIG_IGNORE(iFrontendInformation);
class iFrontendInformation: public iFrontendInformation_ENUMS, public iObject
{
#ifdef SWIG
	iFrontendInformation();
	~iFrontendInformation();
#endif
public:
	virtual int getFrontendInfo(int w)=0;
	virtual PyObject *getFrontendData()=0;
	virtual PyObject *getFrontendStatus()=0;
	virtual PyObject *getTransponderData(bool original)=0;
	virtual PyObject *getAll(bool original)=0; // a sum of getFrontendData/Status/TransponderData
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iFrontendInformation>, iFrontendInformationPtr);

SWIG_IGNORE(iPauseableService);
class iPauseableService: public iObject
{
#ifdef SWIG
	iPausableService();
	~iPausableService();
#endif
public:

		/* this will set the *state* directly. So just call a SINGLE function of those at a time. */
	virtual RESULT pause()=0;
	virtual RESULT unpause()=0;

		/* hm. */
	virtual RESULT setSlowMotion(int ratio=0)=0;
	virtual RESULT setFastForward(int ratio=0)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iPauseableService>, iPauseableServicePtr);

class iSeekableService_ENUMS
{
#ifdef SWIG
	iSeekableService_ENUMS();
	~iSeekableService_ENUMS();
#endif
public:
	enum { dirForward = +1, dirBackward = -1 };
};

SWIG_IGNORE(iSeekableService);
class iSeekableService: public iSeekableService_ENUMS, public iObject
{
#ifdef SWIG
	iSeekableService();
	~iSeekableService();
#endif
public:
	virtual RESULT getLength(pts_t &SWIG_OUTPUT)=0;
	virtual RESULT seekTo(pts_t to)=0;
	virtual RESULT seekRelative(int direction, pts_t to)=0;
	virtual RESULT getPlayPosition(pts_t &SWIG_OUTPUT)=0;
		/* if you want to do several seeks in a row, you can enable the trickmode.
		   audio will be switched off, sync will be disabled etc. */
	virtual RESULT setTrickmode(int trick=0)=0;
	virtual RESULT isCurrentlySeekable()=0;
	virtual RESULT seekChapter(int) { return -1; }
	virtual RESULT seekTitle(int) { return -1; }
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iSeekableService>, iSeekableServicePtr);

struct iAudioTrackInfo
{
#ifndef SWIG
	std::string m_description;
	std::string m_language; /* iso639 */
	int m_pid; /* for association with the stream. */
#endif
	std::string getDescription() { return m_description; }
	std::string getLanguage() { return m_language; }
	int getPID() { return m_pid; }
};
SWIG_ALLOW_OUTPUT_SIMPLE(iAudioTrackInfo);

SWIG_IGNORE(iAudioTrackSelection);
class iAudioTrackSelection: public iObject
{
#ifdef SWIG
	iAudioTrackSelection();
	~iAudioTrackSelection();
#endif
public:
	virtual int getNumberOfTracks()=0;
	virtual RESULT selectTrack(unsigned int i)=0;
	virtual SWIG_VOID(RESULT) getTrackInfo(struct iAudioTrackInfo &SWIG_OUTPUT, unsigned int n)=0;
	virtual int getCurrentTrack()=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iAudioTrackSelection>, iAudioTrackSelectionPtr);

class iAudioChannelSelection_ENUMS
{
#ifdef SWIG
	iAudioChannelSelection_ENUMS();
	~iAudioChannelSelection_ENUMS();
#endif
public:
	enum { LEFT, STEREO, RIGHT };
};

SWIG_IGNORE(iAudioChannelSelection);
class iAudioChannelSelection: public iAudioChannelSelection_ENUMS, public iObject
{
#ifdef SWIG
	iAudioChannelSelection();
	~iAudioChannelSelection();
#endif
public:
	virtual int getCurrentChannel()=0;
	virtual RESULT selectChannel(int i)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iAudioChannelSelection>, iAudioChannelSelectionPtr);

SWIG_IGNORE(iAudioDelay);
class iAudioDelay: public iObject
{
#ifdef SWIG
	iAudioDelay();
	~iAudioDelay();
#endif
public:
	virtual int getAC3Delay()=0;
	virtual int getPCMDelay()=0;
	virtual void setAC3Delay(int)=0;
	virtual void setPCMDelay(int)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iAudioDelay>, iAudioDelayPtr);

class iRdsDecoder_ENUMS
{
#ifdef SWIG
	iRdsDecoder_ENUMS();
	~iRdsDecoder_ENUMS();
#endif
public:
	enum { RadioText, RtpText };
};

SWIG_IGNORE(iRdsDecoder);
class iRdsDecoder: public iObject, public iRdsDecoder_ENUMS
{
#ifdef SWIG
	iRdsDecoder();
	~iRdsDecoder();
#endif
public:
	virtual std::string getText(int x=RadioText)=0;
	virtual void showRassSlidePicture()=0;
	virtual void showRassInteractivePic(int page, int subpage)=0;
	virtual SWIG_PYOBJECT(ePyObject) getRassInteractiveMask()=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iRdsDecoder>, iRdsDecoderPtr);

SWIG_IGNORE(iSubserviceList);
class iSubserviceList: public iObject
{
#ifdef SWIG
	iSubserviceList();
	~iSubserviceList();
#endif
public:
	virtual int getNumberOfSubservices()=0;
	virtual SWIG_VOID(RESULT) getSubservice(eServiceReference &SWIG_OUTPUT, unsigned int n)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iSubserviceList>, iSubserviceListPtr);

SWIG_IGNORE(iTimeshiftService);
class iTimeshiftService: public iObject
{
#ifdef SWIG
	iTimeshiftService();
	~iTimeshiftService();
#endif
public:
	virtual RESULT startTimeshift()=0;
	virtual RESULT stopTimeshift(bool swToLive=true)=0;
	virtual RESULT setNextPlaybackFile(const char *fn)=0; // not needed by our internal timeshift.. but external plugin...

	virtual int isTimeshiftActive()=0;
			/* this essentially seeks to the relative end of the timeshift buffer */
	virtual RESULT activateTimeshift()=0;
	// Recording can run while the decoder still shows live TV.
	virtual bool isTimeshiftEnabled() const=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iTimeshiftService>, iTimeshiftServicePtr);

SWIG_IGNORE(iTapService);
class iTapService: public iObject
{
public:
	/* Copy the selected transport packets. The caller retains its descriptor. */
	virtual bool startTapToFD(int fd, const std::vector<int> &pids, int packetSize = 188) = 0;
	virtual void stopTapToFD() = 0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iTapService>, iTapServicePtr);

	/* not related to eCueSheet */

class iCueSheet_ENUMS
{
#ifdef SWIG
	iCueSheet_ENUMS();
	~iCueSheet_ENUMS();
#endif
public:
	enum { cutIn = 0, cutOut = 1, cutMark = 2 };
};

SWIG_IGNORE(iCueSheet);
class iCueSheet: public iCueSheet_ENUMS, public iObject
{
#ifdef SWIG
	iCueSheet();
	~iCueSheet();
#endif
public:
	/* returns a list of (pts, what)-tuples */
	virtual PyObject *getCutList() = 0;
	virtual void setCutList(SWIG_PYOBJECT(ePyObject) list) = 0;
	virtual void setCutListEnable(int enable) = 0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iCueSheet>, iCueSheetPtr);

class eWidget;
class PyList;

SWIG_IGNORE(iSubtitleOutput);
class iSubtitleOutput: public iObject
{
public:
	virtual RESULT enableSubtitles(eWidget *parent, SWIG_PYOBJECT(ePyObject) entry)=0;
	virtual RESULT disableSubtitles(eWidget *parent)=0;
	virtual PyObject *getSubtitleList()=0;
	virtual PyObject *getCachedSubtitle()=0;
	/* Subtitle files next to a film (Components/HdsSubtitrariFilm.py). A service that does not show them keeps
	   these answers (-1, delay 0), so only the file player and the DVB service (below) implement them.
	     setExternalSubtitles([(name, language, type, flags), ...])
	         the files found; getSubtitleList lists them after the container streams as
	         (2, 100 + index, type, 0, language, for the deaf 0/1, name), and enableSubtitles with 100 + index shows
	         one. flags: 1 forced, 2 for the deaf. A file keeps its lines if its name is still in the new list.
	     setExternalSubtitleCues(index, [(start_ms, end_ms, text, top), ...])
	         the lines of one file; text lines separated by a newline; top = shown at the top of the picture.
	     setExternalSubtitlePictures(index, kind, path, info, [(start_ms, offset, length), ...])
	         a picture file (kind 5 VobSub: path of the .sub, info = the .idx header, length 0; kind 6 PGS: path of
	         the .sup, one display set per entry); the packets are read from the file when their time comes.
	     setSubtitleDelay(ms) / getSubtitleDelay()
	         shift of all subtitles of the film, files and container streams; > 0 = later.
	   The DVB service (a channel, its timeshift, a .ts recording) shows subtitle files too (setExternalSubtitles,
	   setExternalSubtitleCues, the same list numbers 100, 101, ...; Components/HdsSubtitrariInternet/tv.py), on a clock
	   of their own (lib/service/hdssubtitrareceas.h): the PTS of the decoder on a channel, the play position on a
	   recording. There the delay is the clock value at the start of the film (up to +/- 12 hours), and:
	     setSubtitleSpeed(factor) / getSubtitleSpeed()
	         the times of the file are multiplied by factor (23.976 / 25 = 0.95904: a subtitle made on a 23.976 fps copy
	         of a film shown at 25 fps); the line on screen stays the same (the delay follows); 0.5 .. 2.
	     setSubtitleClockPaused(1 / 0) / getSubtitleClockPaused()
	         the advertisement key: the clock stops (nothing on screen) and goes on from the same place.
	     getSubtitleClock()
	         the clock now, ms; -1 without subtitle files.
	     jumpSubtitle(direction)
	         1: the next line starts now; -1: the line before the one on screen (or the last one shown) starts now; the
	         delay changes. -1 = no such line.
	     getSubtitleCueText(which)
	         0: the line on screen now, or the last one shown; 1: the next line; "" if none.
	   The other services keep these answers (-1, 1.0, 0, ""). */
	virtual RESULT setExternalSubtitles(SWIG_PYOBJECT(ePyObject) entries) { return -1; }
	virtual RESULT setExternalSubtitleCues(int index, SWIG_PYOBJECT(ePyObject) cues) { return -1; }
	virtual RESULT setExternalSubtitlePictures(int index, int kind, const std::string &path, const std::string &info,
		SWIG_PYOBJECT(ePyObject) entries) { return -1; }
	virtual RESULT setSubtitleDelay(int ms) { return -1; }
	virtual int getSubtitleDelay() { return 0; }
	/* Native DVB/teletext timing only; independent of subtitle files and their clock. Positive = later. */
	virtual RESULT setNativeSubtitleDelay(int ms) { return -1; }
	virtual int getNativeSubtitleDelay() { return 0; }
	virtual RESULT setSubtitleSpeed(double factor) { return -1; }
	virtual double getSubtitleSpeed() { return 1.0; }
	virtual RESULT setSubtitleClockPaused(int paused) { return -1; }
	virtual int getSubtitleClockPaused() { return 0; }
	virtual int getSubtitleClock() { return -1; }
	virtual RESULT jumpSubtitle(int direction) { return -1; }
	virtual std::string getSubtitleCueText(int which) { return ""; }
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iSubtitleOutput>, iSubtitleOutputPtr);

SWIG_IGNORE(iMutableServiceList);
class iMutableServiceList: public iObject
{
#ifdef SWIG
	iMutableServiceList();
	~iMutableServiceList();
#endif
public:
		/* flush changes */
	virtual RESULT flushChanges()=0;
		/* adds a service to a list */
	virtual RESULT addService(eServiceReference &ref, eServiceReference before=eServiceReference())=0;
		/* removes a service from a list */
	virtual RESULT removeService(eServiceReference &ref)=0;
		/* moves a service in a list, only if list suppports a specific sort method. */
		/* pos is the new, absolute position from 0..size-1 */
	virtual RESULT moveService(eServiceReference &ref, int pos)=0;
		/* set name of list, for bouquets this is the visible bouquet name */
	virtual RESULT setListName(const std::string &name)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iMutableServiceList>, iMutableServiceListPtr);

SWIG_IGNORE(iListableService);
class iListableService: public iObject
{
#ifdef SWIG
	iListableService();
	~iListableService();
#endif
public:
#ifndef SWIG
		/* legacy interface: get a list */
	virtual RESULT getContent(std::list<eServiceReference> &list, bool sorted=false)=0;
#endif
	virtual PyObject *getContent(const char* format, bool sorted=false)=0;

		/* new, shiny interface: streaming. */
	virtual SWIG_VOID(RESULT) getNext(eServiceReference &SWIG_OUTPUT)=0;

	// Consume a bounded slice of this cursor, returning ([(comparison key, flags)], exhausted).
	PyObject *hdsNumberRows();

		/* use this for sorting. output is not sorted because of either
		 - performance reasons: the whole list must be buffered or
		 - the interface would be restricted to a list. streaming
		   (as well as a future "active" extension) won't be possible.
		*/
	virtual int compareLessEqual(const eServiceReference &, const eServiceReference &)=0;

	virtual SWIG_VOID(RESULT) startEdit(ePtr<iMutableServiceList> &SWIG_OUTPUT)=0;

		/* ref's place among the list channels, counted as in the channel list (1, 2, ...; folders and markers are not
		   counted, entries with the same reference to compare are equal): 0 when not among the first limit entries.
		   Consumes list, like getContent. Lists that do not know count answer -1 (then it is read with
		   getContent). Placed at the end of the interface, so the places of the methods above remain the same. */
	virtual int hdsChannelNumber(const eServiceReference &ref, int limit) { (void)ref; (void)limit; return -1; }
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iListableService>, iListableServicePtr);

#ifndef SWIG
	/* a helper class which can be used as argument to stl's sort(). */
class iListableServiceCompare
{
	ePtr<iListableService> m_list;
public:
	iListableServiceCompare(iListableService *list): m_list(list) { }
	bool operator()(const eServiceReference &a, const eServiceReference &b)
	{
		return m_list->compareLessEqual(a, b);
	}
};
#endif

SWIG_IGNORE(iServiceOfflineOperations);
class iServiceOfflineOperations: public iObject
{
#ifdef SWIG
	iServiceOfflineOperations();
	~iServiceOfflineOperations();
#endif
public:
		/* to delete a service, forever. */
	virtual RESULT deleteFromDisk(int simulate=1)=0;

		/* for transferring a service... */
	virtual SWIG_VOID(RESULT) getListOfFilenames(std::list<std::string> &SWIG_OUTPUT)=0;
	
		/* a blocking call to reindex a file */
	virtual int reindex() = 0;

		// TODO: additional stuff, like a conversion interface?
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iServiceOfflineOperations>, iServiceOfflineOperationsPtr);

class eHdsTapProgram;
SWIG_IGNORE(iStreamableService);
class iStreamableService: public iObject
{
#ifdef SWIG
	iStreamableService();
	~iStreamableService();
#endif
public:
#ifndef SWIG
	/* Native clients read PIDs on worker threads without a Python interpreter. */
	virtual ePtr<eHdsTapProgram> nativeStreamData();
#endif
		/* returns a dict:
			{ "demux": <n>,
			  "pids": [(x,type),(y,type),(z,type),..],
			  ...
			}
			with type being "video", "audio", "pmt", "pat"...
		*/
	virtual PyObject *getStreamingData()=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iStreamableService>, iStreamableServicePtr);

SWIG_IGNORE(iStreamedService);
class iStreamedService: public iObject
{
#ifdef SWIG
	iStreamedService();
	~iStreamedService();
#endif
public:
	virtual PyObject *getBufferCharge()=0;
	virtual int setBufferSize(int size)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iStreamedService>, iStreamedServicePtr);

class iServiceKeys_ENUMS
{
#ifdef SWIG
	iServiceKeys_ENUMS();
	~iServiceKeys_ENUMS();
#endif
public:
	enum {
		keyLeft,
		keyRight,
		keyUp,
		keyDown,
		keyOk,
		keyUser = 0x100
	};
};

SWIG_IGNORE(iServiceKeys);
class iServiceKeys: public iServiceKeys_ENUMS, public iObject
{
#ifdef SWIG
	iServiceKeys();
	~iServiceKeys();
#endif
public:
	virtual SWIG_VOID(RESULT) keyPressed(int key)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iServiceKeys>, iServiceKeysPtr);

class iPlayableService_ENUMS
{
#ifdef SWIG
	iPlayableService_ENUMS();
	~iPlayableService_ENUMS();
#endif
public:
	enum {
			/* these first two events are magical, and should only
			   be generated if you know what you're doing. */
		evStart,
		evEnd,

		evTunedIn,
		evTuneFailed,

			/* when iServiceInformation is implemented:*/
		evUpdatedEventInfo,
		evUpdatedInfo,

			/* when seek() is implemented: */
		evSeekableStatusChanged, /* for example when timeshifting */

		evEOF,
		evSOF, /* bounced against start of file (when seeking backwards) */

			/* when cueSheet is implemented */
		evCuesheetChanged,

			/* when rdsDecoder is implemented */
		evUpdatedRadioText,
		evUpdatedRtpText,

			/* Radio Screenshow Support */
		evUpdatedRassSlidePic,
		evUpdatedRassInteractivePicMask,

		evVideoSizeChanged,
		evVideoFramerateChanged,
		evVideoProgressiveChanged,

		evBuffering,

		evStopped,

			/* image range changed (sGamma); at the queue, so the numbers above do not shift */
		evVideoGammaChanged,

			/* AIT HbbTV of the played channel was read, changed or disappeared (sHBBTVAit); at the queue */
		evHBBTVInfo,

			/* the PMT of the playing DVB channel was read again (OE-Alliance: after evUpdatedInfo); the themes made for
			   OE-Alliance reread the tuner data on it (MercPliExtraInfo, VfdDisplay); at the tail */
		evNewProgramInfo,
		evFccFailed,
		evServiceNameChanged, /* SDT renamed the playing service without a new PMT. */

			/* the timeshift buffer is not written any more: its storage is almost full or gone, or the file met the limit
			   of the file system; what was saved can still be played; at the tail */
		evHdsTimeshiftEnded,

		evUser = 0x100
	};
};

SWIG_IGNORE(iPlayableService);
class iPlayableService: public iPlayableService_ENUMS, public iObject
{
#ifdef SWIG
	iPlayableService();
	~iPlaybleService();
#endif
	friend class iServiceHandler;
public:
#ifndef SWIG
	virtual RESULT connectEvent(const sigc::slot<void(iPlayableService*, int)> &event, ePtr<eConnection> &connection)=0;
#endif
	virtual RESULT start()=0;
	virtual RESULT stop()=0;
			/* might have to be changed... */
	virtual RESULT setTarget(int target)=0;
	virtual SWIG_VOID(RESULT) seek(ePtr<iSeekableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) pause(ePtr<iPauseableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) info(ePtr<iServiceInformation> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) audioTracks(ePtr<iAudioTrackSelection> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) audioChannel(ePtr<iAudioChannelSelection> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) subServices(ePtr<iSubserviceList> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) frontendInfo(ePtr<iFrontendInformation> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) timeshift(ePtr<iTimeshiftService> &SWIG_OUTPUT)=0;
	/* Native service ABI: tap follows timeshift, including on unsupported players. */
	virtual SWIG_VOID(RESULT) tap(ePtr<iTapService> &SWIG_NAMED_OUTPUT(out)) { out = 0; return -1; }
	virtual SWIG_VOID(RESULT) cueSheet(ePtr<iCueSheet> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) subtitle(ePtr<iSubtitleOutput> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) audioDelay(ePtr<iAudioDelay> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) rdsDecoder(ePtr<iRdsDecoder> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) stream(ePtr<iStreamableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) streamed(ePtr<iStreamedService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) keys(ePtr<iServiceKeys> &SWIG_OUTPUT)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iPlayableService>, iPlayableServicePtr);

class iRecordableService_ENUMS
{
#ifdef SWIG
	iRecordableService_ENUMS();
	~iRecordableService_ENUMS();
#endif
public:
	enum {
		evStart,
		evEnd,
		evTunedIn,
		evTuneFailed,
		evRecordRunning,
		evRecordStopped,
		evNewProgramInfo,
		evRecordFailed,
		evRecordWriteError,
		evNewEventInfo
	};
	enum {
		NoError=0,
		errOpenRecordFile=-1,
		errNoDemuxAvailable=-2,
		errNoTsRecorderAvailable=-3,
		errDiskFull=-4,
		errTuneFailed=-255,
		errMisconfiguration = -256,
		errNoResources = -257,
	};
};

SWIG_IGNORE(iRecordableService);
class iRecordableService: public iRecordableService_ENUMS, public iObject
{
#ifdef SWIG
	iRecordableService();
	~iRecordableService();
#endif
public:
#ifndef SWIG
	virtual RESULT connectEvent(const sigc::slot<void(iRecordableService*, int)> &event, ePtr<eConnection> &connection)=0;
#endif
	virtual SWIG_VOID(RESULT) getError(int &SWIG_OUTPUT)=0;
	virtual RESULT prepare(const char *filename, time_t begTime=-1, time_t endTime=-1, int eit_event_id=-1, const char *name=0, const char *descr=0, const char *tags=0)=0;
	virtual RESULT prepareStreaming()=0;
	virtual RESULT start(bool simulate=false)=0;
	virtual RESULT stop()=0;
	virtual SWIG_VOID(RESULT) frontendInfo(ePtr<iFrontendInformation> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) stream(ePtr<iStreamableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) subServices(ePtr<iSubserviceList> &SWIG_OUTPUT)=0;
		/* HDSatelit: this recording is a network stream that stops as soon as the live service needs its tuner; the
		   channel list then counts its channel uses as released (lib/dvb/hdscedare.h). Before prepare(); -1 when the
		   service cannot */
	virtual RESULT setYieldsToZap(bool yields) { return -1; }
		/* HDSatelit: "decode later" recording: not given to the conditional access module (nor CI), so packets
		   reach the disk encrypted; ECM PIDs from PMT, EIT and TDT are additionally recorded, and next to the file
		   <file>.hdsdecodare is written. pe_televizor: same service was on TV at startup (driver binds its
		   key also to recording channels, so part of the file may come out clear). First call comes before
		   prepare(); one after (before start()) changes only pe_televizor. -1 when service cannot or when it
		   is too late */
	virtual RESULT setDecodareMaiTarziu(bool on, bool pe_televizor) { return -1; }
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iRecordableService>, iRecordableServicePtr);

extern PyObject *New_iRecordableServicePtr(const ePtr<iRecordableService> &ref); // defined in enigma_python.i

inline PyObject *PyFrom(ePtr<iRecordableService> &c)
{
	return New_iRecordableServicePtr(c);
}

#ifndef SWIG
#ifdef PYTHON_REFCOUNT_DEBUG
inline ePyObject Impl_New_iRecordableServicePtr(const char* file, int line, const ePtr<iRecordableService> &ptr)
{
	return ePyObject(New_iRecordableServicePtr(ptr), file, line);
}
#define NEW_iRecordableServicePtr(ptr) Impl_New_iRecordableServicePtr(__FILE__, __LINE__, ptr)
#else
inline ePyObject Impl_New_iRecordableServicePtr(const ePtr<iRecordableService> &ptr)
{
	return New_iRecordableServicePtr(ptr);
}
#define NEW_iRecordableServicePtr(ptr) Impl_New_iRecordableServicePtr(ptr)
#endif
#endif // SWIG

SWIG_IGNORE(iServiceHandler);
class iServiceHandler: public iObject
{
#ifdef SWIG
	iServiceHandler();
	~iServiceHandler();
#endif
public:
	virtual SWIG_VOID(RESULT) play(const eServiceReference &, ePtr<iPlayableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) record(const eServiceReference &, ePtr<iRecordableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) list(const eServiceReference &, ePtr<iListableService> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) info(const eServiceReference &, ePtr<iStaticServiceInformation> &SWIG_OUTPUT)=0;
	virtual SWIG_VOID(RESULT) offlineOperations(const eServiceReference &, ePtr<iServiceOfflineOperations> &SWIG_OUTPUT)=0;
};
SWIG_TEMPLATE_TYPEDEF(ePtr<iServiceHandler>, iServiceHandlerPtr);

// Counting a list without Python object or string for each reference. -1 requests the backup path.
int hdsNumarCanale(const eServiceReference &ref, int maxRows = 0);

#endif
