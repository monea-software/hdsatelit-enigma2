/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <cerrno>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <dlfcn.h>
#include <lib/base/hdsstiva.h>
#include <fcntl.h>
#include <fstream>
#include <pthread.h>
#include <sstream>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#include <lib/base/eenv.h>
#include <lib/base/eerror.h>
#include <lib/base/nconfig.h>
#include <lib/gdi/font.h>
#include <lib/gdi/gmaindc.h>

#ifdef _WIN32
/* Windows: fara registre/ucontext; ecranul de cadere arata jurnalul */
#undef __x86_64__
#define NO_OOPS_SUPPORT
#elif defined(__MIPSEL__)
#include <asm/ptrace.h>
#elif defined(__x86_64__) || defined(__aarch64__) || defined(__arm__)
#include <ucontext.h>
#else
/* no register dump for this architecture: the crash screen still shows the log */
#define NO_OOPS_SUPPORT
#endif

#include "xmlgenerator.h"
#include "version_info.h"

/************************************************/

#define CRASH_EMAILADDR "https://hdsatelit.com"
#define INFOFILE "/maintainer.info"
/* HDSatelit: crash log folder, on internal memory (see bsodFatal) */
#define CRASH_LOG_DIR "/home/root/logs"

/*
 * HDSatelit, 0.3.0: the cause of the crash for tools/enigma2.sh, which decides from it whether the crash goes on the
 * account of the 2D acceleration (only with proof, never for any crash). bsodFatal writes it (in RAM, next to the crash
 * log; .nou, then rename) and the script reads and removes it after enigma2 ends:
 *   fel=semnal, semnal=, pc=, lr=, tde=   a fatal signal: the library (or the program) where PC and LR were, with the
 *                                         offset (dladdr: libhiaccel.so is loaded by dlopen at an address that the
 *                                         crash log alone cannot place), and whether a TDE call was running then
 *   fel=python                            an uncaught Python exception (the traceback is in the crash log)
 *   fel=eroare, componenta=               another fatal error (eFatal)
 *   jurnal=                               the crash log
 */
#define HDS_CADERE_MOTIV "/tmp/hds-cadere.motiv"
/* 1 while lib/gdi/accel.cpp runs a TDE call at drawing time */
extern volatile sig_atomic_t hds_tde_in_lucru;
static int s_semnal;
static uintptr_t s_faultPc;
static int s_tde;
static char s_pc[192] = "", s_lr[192] = "";

static void hdsDescrieAdresa(unsigned long adresa, char *text, size_t marime)
{
#ifdef _WIN32
	snprintf(text, marime, "0x%lx", adresa); /* fara dladdr pe Windows */
	return;
#endif
	Dl_info info;
	if (adresa && dladdr((void *)adresa, &info) && info.dli_fname)
		snprintf(text, marime, "%s+0x%lx", info.dli_fname, adresa - (unsigned long)info.dli_fbase);
	else
		snprintf(text, marime, "0x%lx", adresa);
}

static void hdsScrieMotiv(const char *component, const std::string &logfile)
{
	std::string nou = std::string(HDS_CADERE_MOTIV) + ".nou";
	FILE *m = fopen(nou.c_str(), "w");
	if (!m)
		return;
	if (s_semnal)
		fprintf(m, "fel=semnal\nsemnal=%d\npc=%s\nlr=%s\ntde=%d\n", s_semnal, s_pc, s_lr, s_tde);
	else if (!component)
		fprintf(m, "fel=python\n");
	else
		fprintf(m, "fel=eroare\ncomponenta=%s\n", component);
	fprintf(m, "jurnal=%s\n", logfile.c_str());
	fclose(m);
	rename(nou.c_str(), HDS_CADERE_MOTIV);
}

#define RINGBUFFER_SIZE 16384
static char ringbuffer[RINGBUFFER_SIZE];
static unsigned int ringbuffer_head;

static void addToLogbuffer(const char *data, unsigned int len)
{
	while (len)
	{
		unsigned int remaining = RINGBUFFER_SIZE - ringbuffer_head;

		if (remaining > len)
			remaining = len;

		memcpy(ringbuffer + ringbuffer_head, data, remaining);
		len -= remaining;
		data += remaining;
		ringbuffer_head += remaining;
		ASSERT(ringbuffer_head <= RINGBUFFER_SIZE);
		if (ringbuffer_head == RINGBUFFER_SIZE)
			ringbuffer_head = 0;
	}
}

static const std::string getLogBuffer()
{
	unsigned int begin = ringbuffer_head;
	while (ringbuffer[begin] == 0)
	{
		++begin;
		if (begin == RINGBUFFER_SIZE)
			begin = 0;
		if (begin == ringbuffer_head)
			return "";
	}

	if (begin < ringbuffer_head)
		return std::string(ringbuffer + begin, ringbuffer_head - begin);
	else
		return std::string(ringbuffer + begin, RINGBUFFER_SIZE - begin) + std::string(ringbuffer, ringbuffer_head);
}

static void addToLogbuffer(int level, const std::string &log)
{
	addToLogbuffer(log.c_str(), log.size());
}

/* HDSatelit: the log before an error in an external plugin (lib/python/python.cpp, Components/HdsPluginExtern.py) */
std::string bsodLogBuffer()
{
	return getLogBuffer();
}

static const std::string getConfigString(const std::string &key, const std::string &defaultValue)
{
	/* only the settings file: this runs inside a signal handler, where calling into Python
	   (without its lock, possibly from another thread) crashes a second time */
	std::string value = defaultValue;

	// get value from enigma2 settings file
	std::ifstream in(eEnv::resolve("${sysconfdir}/enigma2/settings").c_str());
	if (in.good()) {
		do {
			std::string line;
			std::getline(in, line);
			if (!line.empty() && line[line.size() - 1] == '\r')
				line.resize(line.size() - 1);
			size_t size = key.size();
			if (line.size() > size && !line.compare(0, size, key) && line[size] == '=') {
				value = line.substr(size + 1);
			}
		} while (in.good());
		in.close();
	}

	return value;
}

// BEGIN HDS_CRASH_LANGUAGE
// The crash handler cannot enter Python or alter the process locale. Read only the chosen MO catalog.
class HdsCrashMo
{
	std::ifstream in;
	unsigned long bytes;
	bool big;

	bool word(unsigned long at, unsigned long &value)
	{
		if (at > bytes || bytes - at < 4)
			return false;
		unsigned char b[4];
		in.seekg(at);
		if (!in.read(reinterpret_cast<char *>(b), sizeof(b)))
			return false;
		value = big ? ((unsigned long)b[0] << 24) | ((unsigned long)b[1] << 16) | ((unsigned long)b[2] << 8) | b[3]
			: ((unsigned long)b[3] << 24) | ((unsigned long)b[2] << 16) | ((unsigned long)b[1] << 8) | b[0];
		return true;
	}

	bool entry(unsigned long table, unsigned long index, std::string &text, bool original = false)
	{
		unsigned long length, offset;
		if (!word(table + index * 8, length) || !word(table + index * 8 + 4, offset) ||
			length > 16384 || offset >= bytes || length >= bytes - offset)
			return false;
		text.assign(length + 1, '\0');
		in.seekg(offset);
		if (!in.read(&text[0], length + 1) || text[length] != '\0' || (!original && text.find('\0') != length))
			return false;
		text.resize(length);
		return true;
	}

public:
	explicit HdsCrashMo(const std::string &path) : in(path.c_str(), std::ios::binary), bytes(0), big(false) {}

	std::string text(const char *source)
	{
		in.seekg(0, std::ios::end);
		std::streamoff size = in.tellg();
		if (size < 28 || size > 8 * 1024 * 1024)
			return "";
		bytes = static_cast<unsigned long>(size);
		unsigned long magic, revision, count, originals, translated;
		if (!word(0, magic) || (magic != 0x950412deUL && magic != 0xde120495UL))
			return "";
		big = magic == 0xde120495UL;
		if (!word(4, revision) || (revision >> 16) > 1 || !word(8, count) ||
			!word(12, originals) || !word(16, translated) || originals > bytes || translated > bytes ||
			count > (bytes - originals) / 8 || count > (bytes - translated) / 8)
			return "";
		unsigned long low = 0, high = count;
		while (low < high)
		{
			unsigned long middle = low + (high - low) / 2;
			std::string key;
			if (!entry(originals, middle, key, true))
				return "";
			int order = key.compare(source);
			if (order < 0)
				low = middle + 1;
			else if (order > 0)
				high = middle;
			else
			{
				std::string result;
				return entry(translated, middle, result) ? result : "";
			}
		}
		return "";
	}
};

static std::string hdsCrashLanguage(std::string value)
{
	if (!value.empty() && value[value.size() - 1] == '\r')
		value.resize(value.size() - 1);
	if (value.size() < 2 || (value.size() > 2 && (value.size() < 4 || (value[2] != '_' && value[2] != '-'))))
		return "en";
	for (size_t i = 0; i < value.size(); ++i)
	{
		char c = value[i];
		if (c >= 'A' && c <= 'Z')
			value[i] = c = c - 'A' + 'a';
		if (!((c >= 'a' && c <= 'z') || (i > 2 && c >= '0' && c <= '9') || (i >= 2 && (c == '_' || c == '-'))))
			return "en";
	}
	return value.substr(0, 2);
}

static std::string hdsCrashCatalogText(const std::string &path, const std::string &language,
	const char *source, const char *english)
{
	if (language == "ro")
		return source;
	HdsCrashMo catalog(path);
	std::string translated = catalog.text(source);
	// The path is substituted as text below, never passed through printf or gettext format processing.
	if (translated.empty() || translated == source || (strstr(source, "%s") &&
		(translated.find("%s") == std::string::npos || translated.find("%s", translated.find("%s") + 2) != std::string::npos)))
		return english;
	return translated;
}
// END HDS_CRASH_LANGUAGE

static std::string hdsCrashText(const char *source, const char *english)
{
	const std::string language = hdsCrashLanguage(getConfigString("config.osd.language", "en_EN"));
	return hdsCrashCatalogText(eEnv::resolve("${datadir}/enigma2/po/") + language + "/LC_MESSAGES/enigma2.mo",
		language, source, english);
}

static bool getConfigBool(const std::string &key, bool defaultValue)
{
	std::string value = getConfigString(key, defaultValue ? "true" : "false");
	const char *cvalue = value.c_str();

	if (!strcasecmp(cvalue, "true"))
		return true;
	if (!strcasecmp(cvalue, "false"))
		return false;

	return defaultValue;
}

// Some proc drivers require a whole page-sized read, even for short text.
static std::string hdsCrashNimSockets(const char *path)
{
	int fd = ::open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
	if (fd < 0)
		return std::string("(nim_sockets unavailable: ") + strerror(errno) + ")\n";
	std::string text;
	char buffer[16384];
	while (text.size() < 65536)
	{
		ssize_t count = ::read(fd, buffer, sizeof(buffer));
		if (count > 0)
			text.append(buffer, count);
		else if (count < 0 && errno == EINTR)
			continue;
		else
		{
			if (count < 0)
				text += std::string("\n(nim_sockets read failed: ") + strerror(errno) + ")\n";
			break;
		}
	}
	if (text.size() >= 65536)
		text += "\n(nim_sockets truncated at 65536 bytes)\n";
	::close(fd);
	return text;
}

// A whole name, same characters as in Tools.HardwareInfo.
static std::string hdsModelToken(const std::string &value)
{
	size_t first = value.find_first_not_of(" \t\r\n");
	if (first == std::string::npos)
		return "";
	size_t last = value.find_last_not_of(" \t\r\n");
	if (last - first + 1 > 40)
		return "";
	std::string token = value.substr(first, last - first + 1);
	for (size_t i = 0; i < token.size(); ++i)
	{
		char c = token[i];
		if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
			(c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-'))
			return "";
	}
	return token;
}

// The crash log must be able to identify the model without Python.
static std::string hdsReceiverModel()
{
	std::ifstream rules("/etc/hdsatelit-model");
	std::string line;
	while (std::getline(rules, line))
	{
		size_t sep = line.find('=');
		if (sep == std::string::npos ||
			hdsModelToken(line.substr(0, sep)) != "machinebuild")
			continue;
		std::string model = hdsModelToken(line.substr(sep + 1));
		if (!model.empty())
			return model;
		break;
	}
	const char *paths[] = {
		"/proc/stb/info/boxtype", "/proc/stb/info/vumodel",
		"/proc/stb/info/hwmodel", "/proc/stb/info/gbmodel", "/proc/stb/info/model"
	};
	for (unsigned int i = 0; i < sizeof(paths) / sizeof(paths[0]); ++i)
	{
		std::ifstream in(paths[i]);
		if (!std::getline(in, line))
			continue;
		std::string model = hdsModelToken(line);
		if (i == 1 && !model.empty() && model.compare(0, 2, "vu") != 0)
			model = hdsModelToken("vu" + model);
		if (!model.empty())
			return model;
	}
	const char *keys[] = { "machinebuild", "model" };
	for (unsigned int i = 0; i < sizeof(keys) / sizeof(keys[0]); ++i)
	{
		std::ifstream info("/usr/lib/enigma.info");
		while (std::getline(info, line))
		{
			size_t sep = line.find('=');
			if (sep == std::string::npos || hdsModelToken(line.substr(0, sep)) != keys[i])
				continue;
			std::string value = line.substr(sep + 1);
			size_t first = value.find_first_not_of(" \t\r\n'\"");
			size_t last = value.find_last_not_of(" \t\r\n'\"");
			std::string model = first == std::string::npos ? "" :
				hdsModelToken(value.substr(first, last - first + 1));
			if (!model.empty())
				return model;
			break;
		}
	}
	return "unknown";
}

/*
 * The crash screen uses the faces HdsBold, HdsRegular and Regular, which the skin registers (skin.xml). A crash
 * before the skin is read (an exception while mytest.py imports its modules) finds none of them, and one under
 * another skin may miss the first two: renderText then draws nothing. A missing face is registered here from the
 * font files of the image. AddFont ends in eFatal, and so in bsodFatal again, on a file that is not a font: only
 * a readable file is passed, and the re-entry guard in bsodFatal stops a second pass.
 */
static void bsodEnsureFace(const char *face, const char *file)
{
	fontRenderClass *render = fontRenderClass::getInstance();
	if (!render)
		return;
	ePtr<Font> probe;
	if (render->getFont(probe, face, 20) == 0)
		return;
	static const char *const dirs[] = { "${datadir}/enigma2/HDSatelit/fonts/", "${datadir}/fonts/" };
	for (unsigned int i = 0; i < sizeof(dirs) / sizeof(dirs[0]); ++i)
	{
		std::string path = eEnv::resolve(std::string(dirs[i]) + file);
		struct stat st;
		if (access(path.c_str(), R_OK) == 0 && stat(path.c_str(), &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0)
		{
			render->AddFont(path, face, 100);
			return;
		}
	}
	eDebug("[bsod] no font file for %s", face);
}

/* bsodFatal runs once: a fatal error while it runs (a font file that fails to load, a fault while drawing) would
   start it again from the top; in the same thread the process ends at once, another thread waits for the first one
   to end the process */
static volatile sig_atomic_t bsod_active = 0;
static pthread_t bsod_thread;

void bsodFatal(const char *component)
{
	if (bsod_active)
	{
		if (pthread_equal(bsod_thread, pthread_self()))
			raise(SIGKILL);
		for (;;)
			pause();
	}
	bsod_thread = pthread_self();
	bsod_active = 1;

	std::ostringstream os;
	os << time(0);

	// HDSatelit: on Viper 4K V20 /media is a 64 KB tmpfs, so /media/hdd is not a disk: the log
	// was lost on reboot or didn't fit. Now it stays in CRASH_LOG_DIR, on internal memory (same path in mytest.py,
	// Screens/HdsCrashlogAutoSubmit.py and hds-watchdog.py, which keeps only the last logs). If the folder cannot
	// be written, the log goes to /tmp, so it exists at least until reboot.
	std::string logfile(std::string(CRASH_LOG_DIR "/enigma2_crash_") + os.str() + ".log");

	mkdir(CRASH_LOG_DIR, 0755); /* missing on a new image; if it already exists, the error does not matter */
	FILE *f = fopen(logfile.c_str(), "wb");
	if (!f)
	{
		logfile = "/tmp/enigma2_crash_" + os.str() + ".log";
		f = fopen(logfile.c_str(), "wb");
	}

	hdsScrieMotiv(component, logfile);

	std::string lines = getLogBuffer();
	
		/* find python-tracebacks, and extract "  File "-strings */
	size_t start = 0;
	
	std::string crash_emailaddr = CRASH_EMAILADDR;
	std::string crash_component = "enigma2";

	if (component)
		crash_component = component;
	else
	{
		while ((start = lines.find("\n  File \"", start)) != std::string::npos)
		{
			start += 9;
			size_t end = lines.find("\"", start);
			if (end == std::string::npos)
				break;
			end = lines.rfind("/", end);
				/* skip a potential prefix to the path */
			size_t path_prefix = lines.find("/usr/", start);
			if (path_prefix != std::string::npos && path_prefix < end)
				start = path_prefix;

			if (end == std::string::npos)
				break;

			std::string filename(lines.substr(start, end - start) + INFOFILE);
			std::ifstream in(filename.c_str());
			if (in.good()) {
				std::getline(in, crash_emailaddr) && std::getline(in, crash_component);
				in.close();
			}
		}
	}

	if (f)
	{
		time_t t = time(0);
		struct tm tm;
		char tm_str[32];

		localtime_r(&t, &tm);
		strftime(tm_str, sizeof(tm_str), "%a %b %_d %T %Y", &tm);

		XmlGenerator xml(f);

		xml.open("hdsatelitimage");

		xml.open("enigma2");
		xml.string("crashdate", tm_str);
		xml.string("compiledate", __DATE__);
		xml.string("contactemail", crash_emailaddr);
		xml.comment("Please email this crashlog to above address");

		xml.string("skin", getConfigString("config.skin.primary_skin", "Default Skin"));
		xml.string("sourcedate", enigma2_date);
		xml.string("branch", enigma2_branch);
		xml.string("rev", enigma2_rev);
		xml.string("version", PACKAGE_VERSION);
		xml.close();

		/* the log first: it is the most useful part and must be on disk if a later step fails */
		xml.open("crashlogs");
		xml.cDataFromString("enigma2crashlog", lines);
		xml.close();
		fflush(f);

		/*
		 * HDSatelit (FXC1, 28.11.2026): thread stack that crashes, one line per frame in the form of the line
		 * [bsod] ("library+0xdeplasare (function)"). Until now native crashes and eFatal (ASSERT) had only PC and LR:
		 * from receiver logs (JRN1, 28.11) the 6 signals and part of the 11 signals could not lead to the cause. As in
		 * OE-Alliance (bsod.cpp, print_backtrace: backtrace() and dladdr). Only AFTER the log and reason file are on disk: if
		 * the stack is corrupted and unwinding it crashes, nothing is lost from what was written before. Not on Python
		 * exceptions (NULL component), which have their own stack. Components/HdsBetaTester.felJurnal sends it with
		 * the log.
		 */
		if (component)
		{
			void *cadre[32];
			int n = backtrace(cadre, 32);
			std::string stiva;
			char rand[320];
			bool returnAddress = !s_semnal;
			for (int k = 1; k < n; ++k)
			{
				char loc[192];
				Dl_info info;
				hdsDescrieAdresa((unsigned long)cadre[k], loc, sizeof(loc));
				/* Keep the exact PC and raw offsets. A return address may
				   already point at the first byte of the next function. */
				const uintptr_t address = reinterpret_cast<uintptr_t>(cadre[k]);
				void *lookup = returnAddress && address ? reinterpret_cast<void *>(address - 1) : cadre[k];
				snprintf(rand, sizeof(rand), "[bsod] stiva #%d %s (%s)\n", k, loc,
					dladdr(lookup, &info) && info.dli_sname ? info.dli_sname : "?");
				stiva += rand;
				if (address == s_faultPc)
					returnAddress = true;
			}
			xml.open("crashlogs");
			xml.cDataFromString("enigma2stiva", stiva);
			xml.close();
			fflush(f);
		}

		xml.open("image");
		xml.string("receivermodel", hdsReceiverModel());
		xml.stringFromFile("kernelcmdline", "/proc/cmdline");
		xml.cDataFromString("nimsockets", hdsCrashNimSockets("/proc/bus/nim_sockets"));
		if (!getConfigBool("config.plugins.crashlogautosubmit.sendAnonCrashlog", true)) {
			xml.cDataFromFile("receiverca", "/proc/stb/info/ca");
			xml.cDataFromFile("enigma2settings", eEnv::resolve("${sysconfdir}/enigma2/settings"), ".password=");
		}
		if (getConfigBool("config.plugins.crashlogautosubmit.addNetwork", false)) {
			xml.cDataFromFile("networkinterfaces", "/etc/network/interfaces");
			xml.cDataFromFile("dns", "/etc/resolv.conf");
			xml.cDataFromFile("defaultgateway", "/etc/default_gw");
		}
		/* /etc/wpa_supplicant.conf is never added: it holds WiFi passwords */
		xml.cDataFromFile("imageversion", "/etc/image-version");
		xml.cDataFromFile("imageissue", "/etc/issue.net");
		xml.close();
		fflush(f);

		xml.open("software");
		xml.cDataFromCmd("enigma2software", "opkg list_installed | grep enigma2");
		xml.cDataFromCmd("receiversoftware", "opkg list_installed");
		xml.cDataFromCmd("gstreamersoftware", "opkg list_installed | grep gst");
		xml.close();
		fflush(f);

		xml.open("checksums");
		xml.cDataFromCmd("pythonMD5sum", "find " + eEnv::resolve("${libdir}/enigma2/python/") + " -name \"*.py\" | xargs md5sum");
		xml.close();

		xml.close();

		fclose(f);
	}

	ePtr<gMainDC> my_dc;
	gMainDC::getInstance(my_dc);

	/* every size follows the frame: before the skin is read it is still the start frame (720x576 on the
	   receiver, scaled to the whole television), later the frame of the skin */
	const int w = my_dc->size().width();
	const int h = my_dc->size().height();
	const int margin = w / 20;
	const int top = h / 14;
	const int sizeTitle = h / 24;
	const int sizeText = h / 30;
	const int sizeTrace = h / 40 > 12 ? h / 40 : 12;

	bsodEnsureFace("HdsBold", "HdsBold.ttf");
	bsodEnsureFace("HdsRegular", "HdsRegular.ttf");
	bsodEnsureFace("Regular", "HdsRegular.ttf");

	gPainter p(my_dc);
	p.resetOffset();
	p.resetClip(eRect(ePoint(0, 0), my_dc->size()));
	p.setBackgroundColor(gRGB(0x0A0E17));
	p.setForegroundColor(gRGB(0xF8FAFC));
	p.clear();

	/* the gold bar of the skin */
	const int bar = h / 150 > 3 ? h / 150 : 3;
	p.setForegroundColor(gRGB(0xF59E0B));
	p.fill(eRect(margin, top, w - 2 * margin, bar));

	/* one plain sentence as the title, then what happens next; the technical part comes last and smaller */
	int y = top + bar + h / 40;
	const int titleHeight = sizeTitle * 3 / 2;
	ePtr<gFont> fontTitle = new gFont("HdsBold", sizeTitle);
	p.setFont(fontTitle);
	p.setForegroundColor(gRGB(0xF59E0B));
	p.renderText(eRect(margin, y, w - 2 * margin, titleHeight), hdsCrashText("Receptorul repornește interfața", "The receiver is restarting the interface"), gPainter::RT_HALIGN_LEFT);
	y += titleHeight + h / 80;

	const int textHeight = sizeText * 4 * 13 / 10 + 4;
	ePtr<gFont> fontText = new gFont("HdsRegular", sizeText);
	p.setFont(fontText);
	p.setForegroundColor(gRGB(0xF8FAFC));
	std::string details = hdsCrashText("Detaliile sunt salvate în %s", "Details are saved in %s");
	const size_t pathPosition = details.find("%s");
	if (pathPosition != std::string::npos)
		details.replace(pathPosition, 2, logfile);
	std::string text = hdsCrashText("A apărut o eroare în programul receptorului. Interfața pornește din nou singură în câteva secunde.",
		"An error occurred in the receiver software. The interface will restart automatically in a few seconds.") + "\n" + details;
	p.renderText(eRect(margin, y, w - 2 * margin, textHeight), text, gPainter::RT_WRAP | gPainter::RT_HALIGN_LEFT);
	y += textHeight + h / 60;

	/* the end of the log, where the error is: as many lines as fit, the last line (the error itself) at the bottom */
	const int pad = sizeTrace / 2 + 2;
	eRect traceArea = eRect(margin, y, w - 2 * margin, h - top - y);
	p.setForegroundColor(gRGB(0x151F32));
	p.fill(traceArea);

	ePtr<gFont> fontTrace = new gFont("Regular", sizeTrace);
	int lineHeight = 0;
	if (fontRenderClass::getInstance())
		lineHeight = (int)fontRenderClass::getInstance()->getLineHeight(*fontTrace);
	if (lineHeight <= 0)
		lineHeight = sizeTrace * 5 / 4;
	int maxLines = (traceArea.height() - 2 * pad) / lineHeight;
	if (maxLines < 1)
		maxLines = 1;

	size_t tail = lines.size();
	while (tail > 0 && lines[tail - 1] == '\n')
		--tail;
	start = tail;
	for (int i = 0; i < maxLines && start > 0; ++i)
	{
		size_t nl = lines.rfind('\n', start - 1);
		if (nl == std::string::npos)
		{
			start = 0;
			break;
		}
		start = nl;
	}
	if (start < tail && lines[start] == '\n')
		++start;

	p.setFont(fontTrace);
	p.setForegroundColor(gRGB(0x38BDF8));
	p.renderText(eRect(margin + pad, y + pad, w - 2 * margin - 2 * pad, traceArea.height() - 2 * pad),
		lines.substr(start, tail - start), gPainter::RT_HALIGN_LEFT);
	p.flush();
	/* the render thread shows its spinner at 100,100 of the frame after 2 s of a busy main thread, over the text:
	   the painting above has already hidden a spinner shown before, then the spinner stays off (the process ends below) */
	usleep(200 * 1000);
	if (gRC::getInstance())
		gRC::getInstance()->setSpinnerDC(0);
	sleep(10);

	raise(SIGKILL);
}

#if defined(__MIPSEL__)
void oops(const mcontext_t &context, int dumpcode)
{
	eDebug("PC: %08lx", (unsigned long)context.pc);
	int i;
	for (i=0; i<32; ++i)
	{
		eDebugNoNewLine(" %08x", (int)context.gregs[i]);
		if ((i&3) == 3)
			eDebug("%s", "");
	}
		/* this is temporary debug stuff. */
	if (dumpcode && ((unsigned long)context.pc) > 0x10000) /* not a zero pointer */
	{
		eDebug("As a final action, i will try to dump a bit of code.");
		eDebug("I just hope that this won't crash.");
		int i;
		eDebugNoNewLine("%08lx:", (unsigned long)context.pc);
		for (i=0; i<0x20; ++i)
			eDebugNoNewLine(" %02x", ((unsigned char*)context.pc)[i]);
		eDebug(" (end)");
	}
}
#elif defined(__x86_64__)
void oops(const mcontext_t &context, int dumpcode)
{
	/* order of the REG_* indexes in <sys/ucontext.h>: R8 .. RIP */
	static const char * const names[] = { "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15",
		"RDI", "RSI", "RBP", "RBX", "RDX", "RAX", "RCX", "RSP", "RIP" };
	(void)dumpcode;
	eDebug("PC: %016llx", (unsigned long long)context.gregs[REG_RIP]);
	for (int i = 0; i <= REG_RIP; ++i)
		eDebug(" %-3s %016llx", names[i], (unsigned long long)context.gregs[i]);
}
#elif defined(__aarch64__)
void oops(const mcontext_t &context, int dumpcode)
{
	(void)dumpcode;
	eDebug("PC: %016llx SP: %016llx fault address: %016llx", (unsigned long long)context.pc,
		(unsigned long long)context.sp, (unsigned long long)context.fault_address);
	for (int i = 0; i < 31; ++i)
		eDebug(" X%-2d %016llx", i, (unsigned long long)context.regs[i]);
}
#elif defined(__arm__)
void oops(const mcontext_t &context, int dumpcode)
{
	(void)dumpcode;
	eDebug("PC: %08lx LR: %08lx SP: %08lx fault address: %08lx", (unsigned long)context.arm_pc,
		(unsigned long)context.arm_lr, (unsigned long)context.arm_sp, (unsigned long)context.fault_address);
	eDebug(" R0 %08lx  R1 %08lx  R2 %08lx  R3 %08lx", (unsigned long)context.arm_r0, (unsigned long)context.arm_r1,
		(unsigned long)context.arm_r2, (unsigned long)context.arm_r3);
	eDebug(" R4 %08lx  R5 %08lx  R6 %08lx  R7 %08lx", (unsigned long)context.arm_r4, (unsigned long)context.arm_r5,
		(unsigned long)context.arm_r6, (unsigned long)context.arm_r7);
	eDebug(" R8 %08lx  R9 %08lx R10 %08lx  FP %08lx", (unsigned long)context.arm_r8, (unsigned long)context.arm_r9,
		(unsigned long)context.arm_r10, (unsigned long)context.arm_fp);
	eDebug(" IP %08lx CPSR %08lx", (unsigned long)context.arm_ip, (unsigned long)context.arm_cpsr);
}
#endif

void handleFatalSignal(int signum, siginfo_t *si, void *ctx)
{
	s_semnal = signum;
	s_tde = hds_tde_in_lucru;
#ifndef NO_OOPS_SUPPORT
	ucontext_t *uc = (ucontext_t*)ctx;

	oops(uc->uc_mcontext, signum == SIGSEGV || signum == SIGABRT);

	/* HDSatelit: where PC and LR were (the library and the offset), and whether the TDE was drawing (see above) */
	unsigned long pc = 0, lr = 0;
#if defined(__arm__)
	pc = uc->uc_mcontext.arm_pc;
	lr = uc->uc_mcontext.arm_lr;
#elif defined(__aarch64__)
	pc = uc->uc_mcontext.pc;
	lr = uc->uc_mcontext.regs[30];
#elif defined(__x86_64__)
	pc = uc->uc_mcontext.gregs[REG_RIP];
#elif defined(__MIPSEL__)
	pc = uc->uc_mcontext.pc;
	lr = uc->uc_mcontext.gregs[31];
#endif
	s_faultPc = pc;
	hdsDescrieAdresa(pc, s_pc, sizeof(s_pc));
	hdsDescrieAdresa(lr, s_lr, sizeof(s_lr));
#endif
	eDebug("[bsod] semnalul %d, PC in %s, LR in %s, placa 2D in lucru: %s", signum, s_pc[0] ? s_pc : "?",
		s_lr[0] ? s_lr : "?", s_tde ? "da" : "nu");
	eDebug("-------");
	bsodFatal("enigma2, signal");
}

/*
 * HDSatelit, 0.7.5 (TODO 14.11 09:40, SIGHUP la pornire): who stopped enigma2 with SIGHUP. enigma2 does not catch SIGHUP,
 * so it dies of it (exit code 129) and tools/enigma2.sh could only write "cod 129, cauza necunoscuta" (Octagon SF8008,
 * 13.11.2026, 3.5 minutes after the start): a shell cannot see who signalled its child, and the sender (a kill or
 * killall from a script or a plugin) was gone by then. Only the process that receives the signal can know it, from
 * siginfo: si_code SI_USER / SI_QUEUE / SI_TKILL = sent by a process (si_pid, si_uid), anything else = the kernel (a
 * hangup of a terminal). Here, at that instant, while the sender usually still runs, its name and its parent are read
 * from /proc and written as the cause file for tools/enigma2.sh (fel=extern; the same file, .nou and rename, as
 * hdsScrieMotiv), which puts the sender in hds-caderi.log and in the archive of the cause. Then the default action is
 * put back and the same signal raised again: enigma2 still ends with 129, as before (nothing is hidden or ignored).
 * Only async-signal-safe calls (open, read, write, close, rename, sigaction, raise); no stdio, no eDebug, no malloc.
 */
static size_t hdsAdaugaText(char *buf, size_t n, size_t marime, const char *text)
{
	while (*text && n + 1 < marime)
		buf[n++] = *text++;
	buf[n] = 0;
	return n;
}

static size_t hdsAdaugaNumar(char *buf, size_t n, size_t marime, long valoare)
{
	char cifre[24];
	int k = 0;
	unsigned long v = valoare < 0 ? (unsigned long)(-(valoare + 1)) + 1 : (unsigned long)valoare;
	do
	{
		cifre[k++] = '0' + (char)(v % 10);
		v /= 10;
	} while (v && k < (int)sizeof(cifre));
	if (valoare < 0 && n + 1 < marime)
		buf[n++] = '-';
	while (k > 0 && n + 1 < marime)
		buf[n++] = cifre[--k];
	buf[n] = 0;
	return n;
}

/* /proc/<pid>/<fisier> into text (at most marime - 1 bytes); the length read, 0 when the process is gone */
static size_t hdsCitesteProc(long pid, const char *fisier, char *text, size_t marime)
{
	char cale[64];
	size_t n = hdsAdaugaText(cale, 0, sizeof(cale), "/proc/");
	n = hdsAdaugaNumar(cale, n, sizeof(cale), pid);
	n = hdsAdaugaText(cale, n, sizeof(cale), "/");
	hdsAdaugaText(cale, n, sizeof(cale), fisier);
	text[0] = 0;
	int fd = open(cale, O_RDONLY);
	if (fd < 0)
		return 0;
	ssize_t r = read(fd, text, marime - 1);
	close(fd);
	if (r <= 0)
		return 0;
	text[r] = 0;
	return (size_t)r;
}

/* the name of a process (comm): one line, only plain characters (a comm may hold anything) */
static size_t hdsAdaugaNume(char *buf, size_t n, size_t marime, long pid)
{
	char comm[32];
	size_t r = hdsCitesteProc(pid, "comm", comm, sizeof(comm));
	for (size_t i = 0; i < r && comm[i] != '\n' && n + 1 < marime; ++i)
	{
		char c = comm[i];
		bool bun = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '.' ||
			c == '_' || c == '-' || c == '+' || c == ':' || c == '/';
		buf[n++] = bun ? c : '?';
	}
	buf[n] = 0;
	return n;
}

/* the parent of a process, from /proc/<pid>/stat ("pid (comm) S ppid ..."; comm may hold spaces and parentheses) */
static long hdsParinte(long pid)
{
	char linie[512];
	size_t r = hdsCitesteProc(pid, "stat", linie, sizeof(linie));
	size_t inchis = 0;
	for (size_t i = 0; i < r; ++i)
		if (linie[i] == ')')
			inchis = i;
	if (!inchis || inchis + 4 >= r)
		return -1;
	size_t i = inchis + 4; /* ") S " */
	long ppid = 0;
	bool cifre = false;
	while (i < r && linie[i] >= '0' && linie[i] <= '9')
	{
		ppid = ppid * 10 + (linie[i++] - '0');
		cifre = true;
	}
	return cifre ? ppid : -1;
}

static void hdsSemnalDinAfara(int signum, siginfo_t *si, void *)
{
	int pastrat = errno;
	char buf[512];
	size_t n = hdsAdaugaText(buf, 0, sizeof(buf), "fel=extern\nsemnal=");
	n = hdsAdaugaNumar(buf, n, sizeof(buf), signum);
	n = hdsAdaugaText(buf, n, sizeof(buf), "\ncod=");
	n = hdsAdaugaNumar(buf, n, sizeof(buf), si ? si->si_code : 0x80);
	n = hdsAdaugaText(buf, n, sizeof(buf), "\n");
	if (si && (si->si_code == SI_USER || si->si_code == SI_QUEUE || si->si_code == SI_TKILL) && si->si_pid > 0)
	{
		long pid = si->si_pid;
		long ppid = hdsParinte(pid);
		n = hdsAdaugaText(buf, n, sizeof(buf), "de_la_pid=");
		n = hdsAdaugaNumar(buf, n, sizeof(buf), pid);
		n = hdsAdaugaText(buf, n, sizeof(buf), "\nde_la_uid=");
		n = hdsAdaugaNumar(buf, n, sizeof(buf), (long)si->si_uid);
		n = hdsAdaugaText(buf, n, sizeof(buf), "\nde_la_comm=");
		n = hdsAdaugaNume(buf, n, sizeof(buf), pid);
		n = hdsAdaugaText(buf, n, sizeof(buf), "\n");
		if (ppid > 0)
		{
			n = hdsAdaugaText(buf, n, sizeof(buf), "de_la_parinte=");
			n = hdsAdaugaNumar(buf, n, sizeof(buf), ppid);
			n = hdsAdaugaText(buf, n, sizeof(buf), "\nde_la_parinte_comm=");
			n = hdsAdaugaNume(buf, n, sizeof(buf), ppid);
			n = hdsAdaugaText(buf, n, sizeof(buf), "\n");
		}
	}
	int fd = open(HDS_CADERE_MOTIV ".nou", O_WRONLY | O_CREAT | O_TRUNC, 0644);
	if (fd >= 0)
	{
		ssize_t scris = write(fd, buf, n);
		close(fd);
		if (scris == (ssize_t)n)
			rename(HDS_CADERE_MOTIV ".nou", HDS_CADERE_MOTIV);
	}
	/* the same lines in the output of enigma2 (the debug log, when it is on) */
	static const char antet[] = "[bsod] oprita din afara:\n";
	ssize_t ignorat = write(2, antet, sizeof(antet) - 1);
	ignorat = write(2, buf, n);
	(void)ignorat; /* nothing to do when it fails: the cause file above is what counts */
	/* the default action again and the same signal: it stays blocked until this handler returns, then ends enigma2
	   with the same code as without this handler */
	struct sigaction implicit;
	implicit.sa_handler = SIG_DFL;
	implicit.sa_flags = 0;
	sigemptyset(&implicit.sa_mask);
	sigaction(signum, &implicit, 0);
	errno = pastrat;
	raise(signum);
}

void bsodCatchSignals()
{
	/* HDSatelit (FXC1): backtrace() loads libgcc at the first call; done now, not in bsodFatal, at crash */
	{
		void *cadre[2];
		(void)backtrace(cadre, 2);
	}

	/* HDSatelit: who sent SIGHUP (see hdsSemnalDinAfara) */
	struct sigaction act_hup;
	act_hup.sa_sigaction = hdsSemnalDinAfara;
	act_hup.sa_flags = SA_SIGINFO;
	sigemptyset(&act_hup.sa_mask);
	sigaction(SIGHUP, &act_hup, 0);

	struct sigaction act;
	act.sa_sigaction = handleFatalSignal;
	act.sa_flags = SA_RESTART | SA_SIGINFO;
	if (sigemptyset(&act.sa_mask) == -1)
		perror("sigemptyset");
	
		/* start handling segfaults etc. */
	sigaction(SIGSEGV, &act, 0);
	sigaction(SIGILL, &act, 0);
	sigaction(SIGBUS, &act, 0);
	sigaction(SIGABRT, &act, 0);
}

void bsodLogInit()
{
	logOutput.connect(sigc::ptr_fun(static_cast<void (*)(int, const std::string &)>(&addToLogbuffer)));
}
