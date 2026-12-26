/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <unistd.h>
#include <fcntl.h>
#include <stdio.h>
#include <cstring>
#include <sys/types.h>
#include <sys/ioctl.h>
#include <libsig_comp.h>

#include <lib/actions/action.h>
#include <lib/driver/rc.h>
#include <lib/driver/rcmapper.h>
#include <lib/base/ioprio.h>
#include <lib/base/ebase.h>
#include <lib/base/eenv.h>
#include <lib/base/eerror.h>
#include <lib/base/init.h>
#include <lib/base/init_num.h>
#include <lib/gdi/gmaindc.h>
#include <lib/gdi/glcddc.h>
#include <lib/gdi/grc.h>
#include <lib/gdi/epng.h>
#include <lib/gdi/font.h>
#include <lib/gui/ebutton.h>
#include <lib/gui/elabel.h>
#include <lib/gui/elistboxcontent.h>
#include <lib/gui/ewidget.h>
#include <lib/gui/ewidgetdesktop.h>
#include <lib/gdi/hdsanimatie.h>
#include <lib/gui/ewindow.h>
#include <lib/python/connections.h>
#include <lib/python/python.h>

#include "bsod.h"
#include "version_info.h"

#ifdef HAVE_GSTREAMER
#include <gst/gst.h>
#endif

#ifdef OBJECT_DEBUG
int object_total_remaining;

void object_dump()
{
	printf("%d items left\n", object_total_remaining);
}
#endif

static eWidgetDesktop *wdsk, *lcddsk;

static int prev_ascii_code;

int getPrevAsciiCode()
{
	int ret = prev_ascii_code;
	prev_ascii_code = 0;
	return ret;
}

/* HDSatelit: the character a web remote sends before its faked KEY_ASCII (510), read by getPrevAsciiCode as a typed one */
void setPrevAsciiCode(int code)
{
	prev_ascii_code = code;
}

/*
 * HDSatelit: window animations, with the names requested by the AnimationSetup plugin from OE-Alliance. On receivers that
 * have /proc/stb/fb/animation_current and animation_speed the video board driver does it, as in OE-Alliance; where files
 * are missing enigma2 draws them (below). 1..14 = driver name (simplefade ... stripes), any other value = off (disable).
 */
static void hdsScrieAnimatie(const char *fisier, const char *valoare)
{
	if (access(fisier, W_OK) != 0)
		return;
	FILE *f = fopen(fisier, "w");
	if (!f)
		return;
	fputs(valoare, f);
	fclose(f);
}

/*
 * HDSatelit 0.7.4: where the board does not have the files, the same two functions choose the animations drawn by enigma2
 * (lib/gdi/hdsanimatie.h, lib/gui/ewidgetdesktop.cpp), so the AnimationSetup plugin and our setting (Components/HdsAnimatiiFerestre.py)
 * work on both paths. The board names are gathered in the three drawn ways: *fade and stripes = gradual appearance, slide*,
 * growfromleft and extrudefromleft = short slide, *zoom*, growdrop and popup = slight enlargement. Speed (15..30 in
 * AnimationSetup, 20 default) -> duration 4000 / speed ms (20 = 200 ms, 30 = ~133 ms, 15 = ~267 ms).
 */
static bool hdsAnimatiePlaca()
{
	return access("/proc/stb/fb/animation_current", W_OK) == 0;
}

void setAnimation_current(int a)
{
	// Random selections must respect the session fallback on the native driver too.
	if (a > 0 && hdsAnimatieRezerva())
		a = 1;
	/* 101..107 are software-only IDs, outside the driver ABI (0..14).
	 * Disable the driver first to avoid applying two effects at once. */
	if (a >= 101 && a <= 107)
	{
		hdsScrieAnimatie("/proc/stb/fb/animation_current", "disable");
		eWidgetDesktop::hdsSetAnimatie(a - 97, eWidgetDesktop::hdsAnimatieDurata());
		return;
	}
	static const char *const nume[] = { "disable", "simplefade", "simplezoom", "growdrop", "growfromleft", "extrudefromleft",
		"popup", "slidedrop", "slidefromleft", "slidelefttoright", "sliderighttoleft", "slidetoptobottom", "zoomfromleft",
		"zoomfromright", "stripes" };
	static const int desenat[] = { 0, 1, 3, 3, 2, 2, 3, 2, 2, 2, 2, 2, 3, 3, 1 };
	int i = (a > 0 && a < (int)(sizeof(nume) / sizeof(nume[0]))) ? a : 0;
	if (hdsAnimatiePlaca())
	{
		hdsScrieAnimatie("/proc/stb/fb/animation_current", nume[i]);
		eWidgetDesktop::hdsSetAnimatie(0, eWidgetDesktop::hdsAnimatieDurata());
	}
	else
		eWidgetDesktop::hdsSetAnimatie(desenat[i], eWidgetDesktop::hdsAnimatieDurata());
}

void setAnimation_speed(int speed)
{
	char text[16];
	snprintf(text, sizeof(text), "%d", speed);
	hdsScrieAnimatie("/proc/stb/fb/animation_speed", text);
	eWidgetDesktop::hdsSetAnimatie(eWidgetDesktop::hdsAnimatieFel(), speed > 0 ? 4000 / speed : 200);
}

/* animation of the selected row in lists: only the graphics library of some Vu+ has it; nothing here, as in OE-Alliance without it */
void setAnimation_current_listbox(int)
{
}

/*
 * HDSatelit: each key passes through eRCMapper (lib/driver/rcmapper.h): translation of associated remote
 * controls and code reader capture. Long press is counted before, so it also reaches the reader; the translated
 * key goes to eActionMap with the name and code of the receiver's remote control.
 */
static void deliverKey(eActionMap *actions, const eRCKey &key, int flags)
{
	/* HDSatelit 0.7.4: a pressed key (not the release) stops a window animation: the area jumps to the final image */
	if (!(flags & eRCKey::flagBreak))
		hdsAnimatieOpreste();
	std::string device = key.producer->getIdentifier();
	int code = key.code;
	eRCMapper *mapper = eRCMapper::getInstance();
	if (mapper && mapper->process(key.producer, device, code, flags))
		return;

	if (flags & eRCKey::flagAscii)
	{
		prev_ascii_code = code;
		actions->keyPressed(device, 510 /* faked KEY_ASCII */, 0);
	}
	else
		actions->keyPressed(device, code, flags);
}

void keyEvent(const eRCKey &key)
{
	static eRCKey last(0, 0, 0);
	static int num_repeat;

	ePtr<eActionMap> ptr;
	eActionMap::getInstance(ptr);

	if ((key.code == last.code) && (key.producer == last.producer) && key.flags & eRCKey::flagRepeat)
		num_repeat++;
	else
	{
		num_repeat = 0;
		last = key;
	}

	if (num_repeat == 4)
	{
		deliverKey(ptr, key, eRCKey::flagLong);
		num_repeat++;
	}

	deliverKey(ptr, key, key.flags);
}

/************************************************/
#include <unistd.h>
#include <lib/components/scan.h>
#include <lib/dvb/idvb.h>
#include <lib/dvb/dvb.h>
#include <lib/dvb/db.h>
#include <lib/dvb/dvbtime.h>
#include <lib/dvb/epgcache.h>

class eMain: public eApplication, public sigc::trackable
{
	eInit init;

	ePtr<eDVBDB> m_dvbdb;
	ePtr<eDVBResourceManager> m_mgr;
	ePtr<eDVBLocalTimeHandler> m_locale_time_handler;
	ePtr<eEPGCache> m_epgcache;

public:
	eMain()
	{
		init.setRunlevel(eAutoInitNumbers::main);
		/* TODO: put into init */
		m_dvbdb = new eDVBDB();
		m_mgr = new eDVBResourceManager();
		m_locale_time_handler = new eDVBLocalTimeHandler();
		m_epgcache = new eEPGCache();
		m_mgr->setChannelList(m_dvbdb);
	}
	
	~eMain()
	{
		m_dvbdb->saveServicelist();
		m_mgr->releaseCachedChannel();
	}
};

int exit_code;

int main(int argc, char **argv)
{
	if (argc == 2 && !strcmp(argv[1], "--hds-smoke"))
	{
		const char *expected = getenv("HDS_SMOKE_EXPECTED_REV");
		if (!expected || strlen(enigma2_rev) < 10 || strncmp(expected, enigma2_rev, strlen(enigma2_rev)))
		{
			fprintf(stderr, "HDS-SMOKE: source revision mismatch\n");
			return 1;
		}
		setenv("PYTHONDONTWRITEBYTECODE", "1", 1);
		ePython python;
		if (PyRun_SimpleString("from Tools.HdsSmoke import run\nassert run() == 0\n") != 0)
			return 1;
		printf("HDS-SMOKE BUN %s\n", enigma2_rev);
		return 0;
	}
#ifdef MEMLEAK_CHECK
	atexit(DumpUnfreed);
#endif

#ifdef OBJECT_DEBUG
	atexit(object_dump);
#endif

#ifdef HAVE_GSTREAMER
	/* gstplayer inherits the same parser directory when started by ServiceApp. */
	if (access("/dev/dvb/adapter0/video0", F_OK) == 0)
	{
		std::string path = eEnv::resolve("${libdir}/enigma2/gstreamer-1.0");
		const char *extra = getenv("GST_PLUGIN_PATH_1_0");
		if (!extra) extra = getenv("GST_PLUGIN_PATH");
		if (extra && *extra) path.append(":").append(extra);
		setenv("GST_PLUGIN_PATH_1_0", path.c_str(), 1);
	}
	gst_init(&argc, &argv);
#endif

	// set pythonpath if unset
	setenv("PYTHONPATH", eEnv::resolve("${libdir}/enigma2/python").c_str(), 0);
	printf("PYTHONPATH: %s\n", getenv("PYTHONPATH"));
	
	bsodLogInit();

	ePython python;
	eMain main;

#if 1
	ePtr<gMainDC> my_dc;
	gMainDC::getInstance(my_dc);
	
	//int double_buffer = my_dc->haveDoubleBuffering();

	ePtr<gLCDDC> my_lcd_dc;
	gLCDDC::getInstance(my_lcd_dc);


		/* ok, this is currently hardcoded for arabic. */
			/* some characters are wrong in the regular font, force them to use the replacement font */
	for (int i = 0x60c; i <= 0x66d; ++i)
		eTextPara::forceReplacementGlyph(i);
	eTextPara::forceReplacementGlyph(0xfdf2);
	for (int i = 0xfe80; i < 0xff00; ++i)
		eTextPara::forceReplacementGlyph(i);

	eWidgetDesktop dsk(eSize(720, 576));
	eWidgetDesktop dsk_lcd(my_lcd_dc->size());

	dsk.setStyleID(0);
	dsk_lcd.setStyleID(my_lcd_dc->size().width() == 96 ? 2 : 1);

/*	if (double_buffer)
	{
		eDebug(" - double buffering found, enable buffered graphics mode.");
		dsk.setCompositionMode(eWidgetDesktop::cmBuffered);
	} */
	
	wdsk = &dsk;
	lcddsk = &dsk_lcd;

	dsk.setDC(my_dc);
	dsk_lcd.setDC(my_lcd_dc);
	/* RBX2212A: a box whose menu is written straight to the screen (lib/gdi/sdl.cpp) has the drawing surface of the size of the screen from the
	   start; at 720x576 every frame before the skin was enlarged by the processor (thick letters, a jerky wheel) */
	if (getenv("HDS_ECRAN_FB") && my_dc->resolutionX() > 720)
		dsk.resize(eSize(my_dc->resolutionX(), my_dc->resolutionY()));

	ePtr<gPixmap> m_pm;
	loadPNG(m_pm, eEnv::resolve("${datadir}/enigma2/skin_default/pal.png").c_str());
	if (m_pm)
		dsk.setPalette(*m_pm);
	else	/* LOT2212A: the palette of 8-bit pictures only; a deleted file stopped Novaler 4K at every start (13 in a row) */
		eDebug("pal.png not found, the interface starts without its palette");

	dsk.setBackgroundColor(gRGB(0,0,0,0xFF));
#endif

		/* redrawing is done in an idle-timer, so we have to set the context */
	dsk.setRedrawTask(main);
	dsk_lcd.setRedrawTask(main);
	
	
	eDebug("Loading spinners...");
	
	{
		int i;
#define MAX_SPINNER 64
		ePtr<gPixmap> wait[MAX_SPINNER];
		for (i=0; i<MAX_SPINNER; ++i)
		{
			char filename[64];
			std::string rfilename;
			snprintf(filename, sizeof(filename), "${datadir}/enigma2/skin_default/spinner/wait%d.png", i + 1);
			rfilename = eEnv::resolve(filename);
			loadPNG(wait[i], rfilename.c_str());
			
			if (!wait[i])
			{
				if (!i)
					eDebug("failed to load %s! (%m)", rfilename.c_str());
				else
					eDebug("found %d spinner!\n", i);
				break;
			}
		}
		if (i)
			/* HDSatelit: in the top-left corner, in the safe area of the screen (48 px from the edges, Stitch design sheet) */
			my_dc->setSpinner(eRect(ePoint(48, 48), wait[0]->size()), wait, i);
		else
			my_dc->setSpinner(eRect(48, 48, 0, 0), wait, 1);
	}
	
	gRC::getInstance()->setSpinnerDC(my_dc);

	eRCInput::getInstance()->keyEvent.connect(sigc::ptr_fun(keyEvent));
	
	printf("executing main\n");
	
	bsodCatchSignals();

	setIoPrio(IOPRIO_CLASS_BE, 3);

//	python.execute("mytest", "__main__");
	/*
	 * execFile returns non-zero when mytest.py ends with an uncaught exception (PyRun_SimpleFile prints the
	 * traceback and returns -1) or cannot be opened. Only runScreenTest() sits in the try that calls
	 * quitMainloop(5); an exception in the module level imports before it left exit_code at 0, which
	 * enigma2.sh reads as a requested restart: no crash screen, no crash log, not counted as a crash, and
	 * init disables the respawn after ten quick restarts. Such an end takes the Python crash path below.
	 * A code already set by quitMainloop() is kept.
	 */
	if (python.execFile(eEnv::resolve("${libdir}/enigma2/python/mytest.py").c_str()) != 0 && exit_code == 0)
		exit_code = 5;

	extern void setFullsize(); // definend in lib/gui/evideo.cpp
	setFullsize();

	if (exit_code == 5) /* python crash */
	{
		eDebug("(exit code 5)");
		bsodFatal(0);
	}
	
	dsk.paint();
	dsk_lcd.paint();

	{
		gPainter p(my_lcd_dc);
		p.resetClip(eRect(ePoint(0, 0), my_lcd_dc->size()));
		p.clear();
		p.flush();
	}

	return exit_code;
}

eWidgetDesktop *getDesktop(int which)
{
	return which ? lcddsk : wdsk;
}

eApplication *getApplication()
{
	return eApp;
}

void quitMainloop(int exitCode)
{
	FILE *f = fopen("/proc/stb/fp/was_timer_wakeup", "w");
	if (f)
	{
		fprintf(f, "%d", 0);
		fclose(f);
	}
	else
	{
		int fd = open("/dev/dbox/fp0", O_WRONLY);
		if (fd >= 0)
		{
			if (ioctl(fd, 10 /*FP_CLEAR_WAKEUP_TIMER*/) < 0)
				eDebug("FP_CLEAR_WAKEUP_TIMER failed (%m)");
			close(fd);
		}
		else
			eDebug("open /dev/dbox/fp0 for wakeup timer clear failed!(%m)");
	}
	exit_code = exitCode;
	eApp->quit(0);
}

static void sigterm_handler(int num)
{
	quitMainloop(128 + num);
}

void runMainloop()
{
	struct sigaction act;

	act.sa_handler = sigterm_handler;
	act.sa_flags = SA_RESTART;

	if (sigemptyset(&act.sa_mask) == -1)
		perror("sigemptyset");
	if (sigaction(SIGTERM, &act, 0) == -1)
		perror("SIGTERM");

	eApp->runLoop();
}

const char *getEnigmaVersionString()
{
	/* "0.6.7 2026-10-25": version from AC_INIT and commit date (format read by Components/About.py), without the git
	   branch name */
	static std::string version = std::string(PACKAGE_VERSION) + ' ' + enigma2_date;
	return version.c_str();
}

#include <malloc.h>

void dump_malloc_stats(void)
{
#if defined(__GLIBC__) && (__GLIBC__ > 2 || (__GLIBC__ == 2 && __GLIBC_MINOR__ >= 33))
	struct mallinfo2 mi = mallinfo2(); /* mallinfo is deprecated and overflows past 2 GB */
	eDebug("MALLOC: %zu total", mi.uordblks);
#elif defined(__GLIBC__)
	struct mallinfo mi = mallinfo();
	eDebug("MALLOC: %d total", mi.uordblks);
#else
	/* HDSatelit (SPK0512B): musl does not have mallinfo; here the process data memory (/proc/self/statm, 6 field) */
	long pagini = 0, date = 0;
	FILE *f = fopen("/proc/self/statm", "r");
	if (f)
	{
		if (fscanf(f, "%ld %*s %*s %*s %*s %ld", &pagini, &date) != 2)
			date = 0;
		fclose(f);
	}
	eDebug("MALLOC: %ld total (statm data)", date * sysconf(_SC_PAGESIZE));
#endif
}
