/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
/*
 * Rewritten for SDL2.
 */
#include <lib/gdi/sdl.h>
#include <lib/actions/action.h>
#include <lib/base/init.h>
#include <lib/base/init_num.h>
#include <lib/driver/rc.h>
#include <lib/driver/input_fake.h>
#include <lib/driver/rcsdl.h>
#include <lib/driver/hdsentrari.h>
#include <lib/gdi/fb.h>
#include <lib/gdi/hdsdrm.h>

#include <SDL.h>
#include <fcntl.h>
#include <unistd.h>
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <sys/mman.h>
#ifdef __linux__
#include <sys/ioctl.h>
#include <linux/fb.h>
#include <linux/kd.h>
#endif

/*
 * Mouse in emulator: right click = EXIT (Back, the most used key), middle click (wheel)
 * = MENU, wheel = up/down. The receiver's web interface mouse
 * uses the same gestures (Components/HdsMouseEcran.py). Left click is
 * written to /tmp/e2mouse ("click x y clicks"), where the emulator plugin reads it to
 * determine which list or button is under the mouse. Without a reader, the write does nothing.
 */
static void sdlSendRcKey(int code)
{
	eRCInput *input = eRCInput::getInstance();
	eRCDevice *device = input ? input->getDevice("SDL") : nullptr;
	if (!device || input->islocked())
		return;
	input->keyPressed(eRCKey(device, code, eRCKey::flagMake));
	input->keyPressed(eRCKey(device, code, eRCKey::flagBreak));
}

/* PCX1112A: a key with its state (pressed/released), for controllers: as long as the button is held, the key is held */
static void sdlRcKeyFlag(int code, int flags)
{
	eRCInput *input = eRCInput::getInstance();
	eRCDevice *device = input ? input->getDevice("SDL") : nullptr;
	if (!device || input->islocked() || !code)
		return;
	input->keyPressed(eRCKey(device, code, flags));
}

/* controllers (SDL GameController): opened on connection, closed on removal; key mapping: lib/driver/hdsentrari.h */
static SDL_GameController *s_controlere[16];
static hdsentrari::StareAxe s_axe;

static void sdlControlerEvent(const SDL_Event &event)
{
	using namespace hdsentrari;
	switch (event.type) {
	case SDL_CONTROLLERDEVICEADDED: {
		SDL_GameController *c = SDL_GameControllerOpen(event.cdevice.which);
		if (c) {
			for (int i = 0; i < 16; ++i)
				if (!s_controlere[i]) { s_controlere[i] = c; break; }
			eWarning("[gSDLDC] controler: %s", SDL_GameControllerName(c));
		}
		break;
	}
	case SDL_CONTROLLERDEVICEREMOVED: {
		SDL_GameController *c = SDL_GameControllerFromInstanceID(event.cdevice.which);
		for (int i = 0; i < 16; ++i)
			if (s_controlere[i] == c) s_controlere[i] = nullptr;
		if (c)
			SDL_GameControllerClose(c);
		break;
	}
	case SDL_CONTROLLERBUTTONDOWN:
		sdlRcKeyFlag(butonTasta(event.cbutton.button), eRCKey::flagMake);
		break;
	case SDL_CONTROLLERBUTTONUP:
		sdlRcKeyFlag(butonTasta(event.cbutton.button), eRCKey::flagBreak);
		break;
	case SDL_CONTROLLERAXISMOTION: {
		int e = 0, a = 0;
		if (axa(s_axe, event.caxis.axis, event.caxis.value, e, a)) {
			if (e) sdlRcKeyFlag(e, eRCKey::flagBreak);
			if (a) sdlRcKeyFlag(a, eRCKey::flagMake);
		}
		break;
	}
	}
}

static void sdlWriteFifo(const char *linie)
{
	int fd = open("/tmp/e2mouse", O_WRONLY | O_NONBLOCK);
	if (fd >= 0) {
		if (write(fd, linie, strlen(linie)) < 0)
			eDebug("[gSDLDC] mouse write failed");
		close(fd);
	}
}

/* drag with left button on list scrollbars -- previously only SDL_MOUSEBUTTONDOWN
 * reached here, SDL_MOUSEMOTION/SDL_MOUSEBUTTONUP were not even passed by
 * thread()/pumpEvent(). While the left button is held, every movement sends "drag x
 * y" to the same /tmp/e2mouse FIFO; on release, "dragend". The EmulatorMouse plugin
 * (Python) decides if the movement falls on a list/scrollbar and moves the selection
 * proportionally -- the C++ part only transmits positions, it knows nothing about screens. */
static bool s_mouseLeftDown = false;

static void sdlMouseEvent(const SDL_Event &event)
{
	if (event.type == SDL_MOUSEWHEEL) {
		int y = event.wheel.y;
		if (event.wheel.direction == SDL_MOUSEWHEEL_FLIPPED)
			y = -y;
		/* PCX1112A: with Ctrl held, the wheel controls volume (on the image, when there is nothing to scroll, also with Ctrl) */
		if (SDL_GetModState() & KMOD_CTRL) {
			if (y > 0)
				sdlSendRcKey(KEY_VOLUMEUP);
			else if (y < 0)
				sdlSendRcKey(KEY_VOLUMEDOWN);
			return;
		}
		if (y > 0)
			sdlSendRcKey(KEY_UP);
		else if (y < 0)
			sdlSendRcKey(KEY_DOWN);
		return;
	}
	if (event.type == SDL_MOUSEMOTION) {
		if (s_mouseLeftDown) {
			char linie[64];
			int n = snprintf(linie, sizeof(linie), "drag %d %d\n", event.motion.x, event.motion.y);
			if (n > 0)
				sdlWriteFifo(linie);
		}
		return;
	}
	if (event.type == SDL_MOUSEBUTTONUP) {
		if (event.button.button == SDL_BUTTON_LEFT && s_mouseLeftDown) {
			s_mouseLeftDown = false;
			char linie[64];
			int n = snprintf(linie, sizeof(linie), "dragend %d %d\n", event.button.x, event.button.y);
			if (n > 0)
				sdlWriteFifo(linie);
		}
		return;
	}
	switch (event.button.button) {
	case SDL_BUTTON_RIGHT:
		sdlSendRcKey(KEY_EXIT);
		break;
	case SDL_BUTTON_MIDDLE:
		sdlSendRcKey(KEY_MENU);
		break;
	case SDL_BUTTON_LEFT: {
		s_mouseLeftDown = true;
		char linie[64];
		int n = snprintf(linie, sizeof(linie), "click %d %d %d\n", event.button.x, event.button.y, event.button.clicks);
		if (n > 0)
			sdlWriteFifo(linie);
		break;
	}
	}
}

/*
 * Menus with alpha for the emulator window (channel image under menus): when HDS_OSD_SHM exists (e.g.,
 * /dev/shm/hds-osd), on every draw the menu surface (ARGB, with true alpha) is copied to shared memory. punte.py
 * reads it and sends it to the window, which places the channel image underneath.
 */
static void sdlOsdShm(SDL_Surface *osd)
{
	static int checked = 0;
	static const char *path = nullptr;
	static unsigned char *mem = nullptr;
	static size_t size = 0;
	if (!checked) {
		checked = 1;
		path = getenv("HDS_OSD_SHM");
		if (path && !*path)
			path = nullptr;
	}
	if (!path || !osd || !osd->pixels)
		return;
	size_t need = 24 + (size_t)osd->pitch * osd->h;
	if (!mem) {
		int fd = open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
		if (fd < 0 || ftruncate(fd, need) < 0) {
			if (fd >= 0)
				close(fd);
			eWarning("[gSDLDC] OSD shm %s: %m", path);
			path = nullptr;
			return;
		}
		void *m = mmap(nullptr, need, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
		close(fd);
		if (m == MAP_FAILED) {
			eWarning("[gSDLDC] OSD shm mmap: %m");
			path = nullptr;
			return;
		}
		mem = (unsigned char *)m;
		size = need;
		uint32_t hdr[5] = { (uint32_t)osd->w, (uint32_t)osd->h, (uint32_t)osd->pitch, 0, 0 };
		memcpy(mem + 4, hdr, sizeof(hdr));
		memcpy(mem, "HOSD", 4);
		eDebug("[gSDLDC] OSD with alpha in %s (%dx%d)", path, osd->w, osd->h);
	}
	if (need > size)
		return;
	uint32_t seq;
	memcpy(&seq, mem + 16, 4);
	seq |= 1;
	memcpy(mem + 16, &seq, 4);
	memcpy(mem + 24, osd->pixels, (size_t)osd->pitch * osd->h);
	seq++;
	memcpy(mem + 16, &seq, 4);
}

/*
 * RBX2212A: the direct screen (HDS_ECRAN_FB=/dev/fb0, set by enigma2.sh on boxes without a graphics layer of their own: HK1 RBOX R1).
 * SDL2 has there only its DirectFB driver: every flip went through a software blend of the whole 1080p frame (the drawing thread was
 * always busy, the requests piled up in the queue, the menu answered late and closing took half a minute), and DirectFB brought its own
 * arrow, its own signal thread (a crash at every stop) and its own reading of the input devices. Here the menu is written straight to
 * the frame buffer, only the lines that changed; the video frame, when there is one, is still put under it by the SDL software renderer,
 * in memory. Where the chip gives more pages (lib/gdi/hdsdrm.h) the changed pieces go to a hidden page and the whole change is seen at once.
 * No window and no SDL video driver. Until the first screen of this process (/var/run/hds-primul-ecran) the start picture
 * (HDS_FUNDAL_PORNIRE, 1920x1080 BGRX) lies under the menu, as backdrop.mvi does on the receivers with a video layer.
 */
extern int (*hdsSpinnerPasUs)();      /* lib/gdi/grc.cpp */
extern int hdsSpinnerAsteptareMs;

namespace {
struct EcranDirect
{
	uint8_t *mem = nullptr;
	size_t lungime = 0;
	int w = 0, h = 0, pas = 0;
	std::vector<uint32_t> vazut;    /* the last menu frame written (ARGB) */
	std::vector<uint32_t> fundal;   /* the start picture, empty when there is none (any more) */
	SDL_Surface *umbra = nullptr;   /* menu over video, in memory */
	int intregi = 0;                /* how many of the next frames are written whole */

	/* the pages: 1 and 2, of our own, are shown by turns while something moves; 0, the memory on the screen of /dev/fb0, when nothing does.
	   `mem` is not that memory, only the copy that the kernel carries to it later: written together with page 0, for the programs that read
	   it (the screenshot) or draw in it (the browser of the HbbTV pages). For each page the piece of every line that it does not have yet.
	   `lacat`: the frame is taken by the thread that draws and written by the output thread, `pagina` is changed only by the second one. */
	static const int PAGINI = eHdsDrm::PAGINI;
	uint8_t *pag[PAGINI] = {};
	int pas_pag[PAGINI] = {}, pagina = 0;
	bool multe = false, intreg = false;
	const uint8_t *gata = nullptr;  /* a picture made whole somewhere else (video under the menu, another program), instead of the menu frame */
	int pas_gata = 0;
	/* another program has the screen (fbClass::lock): the interface shows nothing; what that program draws in /dev/fb0 is looked at some 30
	   times a second and shown whole, as the menu is, instead of being carried to the screen by the kernel, line after line */
	std::atomic<bool> cedat{ false };
	std::vector<uint32_t> al_lui;
	unsigned trecere = 0;
	bool rotita = true;             /* only the wheel has turned since the last output */
	std::mutex lacat;
	double luat = 0;
	unsigned cadru = 0;
	unsigned cereri = 0;            /* the windows for the small picture asked for before the last frame was taken */
	struct Bucata { int x0, x1; };
	std::vector<Bucata> lipsa[PAGINI];
	std::chrono::steady_clock::time_point inceput;   /* of the last frame taken (HDS_ECRAN_MASOARA=1: times and checks in the log) */

	bool activ() const { return mem != nullptr; }
	/* how long the output thread waits for something to do, ms; 0 = as long as it takes. Page 0 has to come back when nothing moves. */
	int asteapta() const { return cedat ? 30 : pagina ? 200 : 0; }

	bool deschide()
	{
#ifdef __linux__
		const char *cale = getenv("HDS_ECRAN_FB");
		if (!cale || !*cale)
			return false;
		int fd = open(cale, O_RDWR | O_CLOEXEC);
		if (fd < 0) {
			eWarning("[gSDLDC] %s: %m", cale);
			return false;
		}
		struct fb_var_screeninfo v;
		struct fb_fix_screeninfo f;
		size_t total = 0;
		if (!ioctl(fd, FBIOGET_VSCREENINFO, &v) && !ioctl(fd, FBIOGET_FSCREENINFO, &f)) {
			if (v.bits_per_pixel == 32 && v.red.offset == 16 && v.green.offset == 8 && v.blue.offset == 0) {
				w = v.xres;
				h = v.yres;
				pas = f.line_length;
				total = (size_t)pas * h;
			}
		} else {
			/* tests on a PC: a plain file, with its size in HDS_ECRAN_FB_MOD (1920x1080) */
			const char *mod = getenv("HDS_ECRAN_FB_MOD");
			if (mod && sscanf(mod, "%dx%d", &w, &h) == 2 && w > 0 && h > 0) {
				pas = w * 4;
				total = (size_t)pas * h;
				if (ftruncate(fd, total))
					total = 0;
			}
		}
		if (total) {
			void *m = mmap(NULL, total, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
			if (m != MAP_FAILED) {
				mem = (uint8_t *)m;
				lungime = total;
			}
		}
		close(fd);
		if (!mem) {
			eWarning("[gSDLDC] %s: not a 32 bit BGRX screen, SDL window instead", cale);
			return false;
		}
		/* the text console must not draw its cursor or a kernel message over the menu; it stays so after the exit, with the last picture */
		int tty = open("/dev/tty0", O_RDWR | O_CLOEXEC | O_NOCTTY);
		if (tty >= 0) {
			ioctl(tty, KDSETMODE, KD_GRAPHICS);
			close(tty);
		}
		incarcaFundalul();
		/* the same memory, put above a layer for the picture of the channel (lib/gdi/hdsdrm.h); HDS_ECRAN_DRM=0 leaves it out */
		const char *strat = getenv("HDS_ECRAN_DRM");
		if (!strat || *strat != '0')
			multe = eHdsDrm::ecran().deschide(w, h, pas) && eHdsDrm::ecran().pagini(pag, pas_pag);
		if (multe) {
			/* our pages are written whole the first time, page 0 shows the start picture until the first menu */
			for (int p = 0; p < PAGINI; ++p)
				lipsa[p].assign(h, p ? Bucata{ 0, w } : Bucata{ w, 0 });
			hdsSpinnerPasUs = [] { return eHdsDrm::ecran().panaLaStingere(); };
			if (!fundal.empty())
				hdsSpinnerAsteptareMs = 300; /* nothing else moves on the start picture */
		}
		eDebug("[gSDLDC] direct screen %s %dx%d%s", cale, w, h, fundal.empty() ? "" : ", start picture");
		return true;
#else
		return false;
#endif
	}

	void incarcaFundalul()
	{
		const char *cale = getenv("HDS_FUNDAL_PORNIRE");
		if (!cale || !*cale || w != 1920 || h != 1080)
			return;
		FILE *f = fopen(cale, "rb");
		if (!f)
			return;
		fundal.resize((size_t)w * h);
		if (fread(fundal.data(), 4, fundal.size(), f) != fundal.size())
			fundal.clear();
		fclose(f);
	}

	/* the sign written by HdsBaraPornire.inainteaPrimuluiEcran with the pid of this process */
	void vedePrimulEcran()
	{
		if (fundal.empty())
			return;
		FILE *f = fopen("/var/run/hds-primul-ecran", "r");
		if (!f)
			return;
		int pid = 0;
		bool al_nostru = fscanf(f, "%d", &pid) == 1 && pid == (int)getpid();
		fclose(f);
		if (al_nostru) {
			std::lock_guard<std::mutex> l(lacat);
			std::vector<uint32_t>().swap(fundal);
			hdsSpinnerAsteptareMs = 2000;
			intregi = 5; /* the start-up helpers clear the screen at about the same time */
		}
	}

	/* n menu pixels (ARGB, not premultiplied) over black or over the start picture; the top byte is the transparency over the picture of the
	   channel (premultiplied), read only when the frame buffer is a layer above it */
#if defined(__GNUC__) && !defined(__clang__)
	__attribute__((optimize("O3"))) /* several points at a time: a whole screen is two million of them */
#endif
	static void rand(uint32_t *__restrict d, const uint32_t *__restrict s, const uint32_t *__restrict sub, int n)
	{
		if (!sub) {
			for (int i = 0; i < n; ++i) {
				uint32_t p = s[i], a = p >> 24;
				uint32_t t = p & 0xff000000;
				a += a >> 7;
				d[i] = t | (((p & 0xff00ff) * a >> 8) & 0xff00ff) | (((p & 0x00ff00) * a >> 8) & 0x00ff00);
			}
			return;
		}
		for (int i = 0; i < n; ++i) {
			uint32_t p = s[i], b = sub[i], a = p >> 24;
			a += a >> 7;
			uint32_t c = 256 - a;
			d[i] = 0xff000000 | (((p & 0xff00ff) * a + (b & 0xff00ff) * c) >> 8 & 0xff00ff) | (((p & 0x00ff00) * a + (b & 0x00ff00) * c) >> 8 & 0x00ff00);
		}
	}

	/* The menu, at the size of the screen: what differs from the last frame, in pieces of 64 pixels. With two pages it is only taken here, by the
	   thread that draws, when a drawing is finished (gOpcode::flush): read while the next one was clearing its place, a menu was seen to
	   vanish for a moment. */
	void scrieMeniul(const uint8_t *pixeli, int pas_meniu, int y0 = 0, int y1 = 1 << 30, bool doar_rotita = false)
	{
		std::lock_guard<std::mutex> l(lacat);
		inceput = std::chrono::steady_clock::now();
		cereri = eHdsDrm::ecran().cereri();
		bool tot = intregi > 0 || vazut.size() != (size_t)w * h;
		if (tot)
			vazut.resize((size_t)w * h);
		if (intregi > 0)
			--intregi;
		rotita &= doar_rotita && !tot;
		if (tot) {
			y0 = 0;
			y1 = h;
		}
		for (int y = std::max(y0, 0); y < std::min(y1, h); ++y) {
			const uint32_t *s = (const uint32_t *)(pixeli + (size_t)y * pas_meniu);
			uint32_t *u = vazut.data() + (size_t)y * w;
			int x0 = 0, x1 = w;
			if (!tot) {
				if (!memcmp(s, u, (size_t)w * 4))
					continue;
				while (x0 + 64 < w && !memcmp(s + x0, u + x0, 64 * 4))
					x0 += 64;
				while (x1 - 64 > x0 && !memcmp(s + x1 - 64, u + x1 - 64, 64 * 4))
					x1 -= 64;
			}
			memcpy(u + x0, s + x0, (size_t)(x1 - x0) * 4);
			if (multe)
				lipseste(y, x0, x1);
			else
				rand((uint32_t *)(mem + (size_t)y * pas) + x0, u + x0, fundal.empty() ? NULL : fundal.data() + (size_t)y * w + x0, x1 - x0);
		}
		intreg |= tot;
		++cadru;
		luat = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - inceput).count();
	}

	/* how many lines of the menu are not as they were taken (tests) */
	int uitate(const uint8_t *pixeli, int pas_meniu)
	{
		std::lock_guard<std::mutex> l(lacat);
		int n = 0;
		for (int y = 0; y < h && vazut.size() == (size_t)w * h; ++y)
			n += memcmp(pixeli + (size_t)y * pas_meniu, vazut.data() + (size_t)y * w, (size_t)w * 4) != 0;
		return n;
	}

	void lipseste(int y, int x0, int x1)
	{
		for (int p = 0; p < PAGINI; ++p) {
			lipsa[p][y].x0 = std::min(lipsa[p][y].x0, x0);
			lipsa[p][y].x1 = std::max(lipsa[p][y].x1, x1);
		}
	}

	/* n points of the screen as they have to be, from the last frame taken */
	void puncte(uint32_t *d, int y, int x, int n) const
	{
		if (gata)
			memcpy(d, gata + (size_t)y * pas_gata + x * 4, (size_t)n * 4);
		else
			rand(d, vazut.data() + (size_t)y * w + x, fundal.empty() ? NULL : fundal.data() + (size_t)y * w + x, n);
	}

	/* what a page does not have yet is written into it */
	bool umplePagina(int p)
	{
		bool ceva = false;
		for (int y = 0; y < h; ++y) {
			const Bucata b = lipsa[p][y];
			if (b.x1 <= b.x0)
				continue;
			puncte((uint32_t *)((p ? pag[p] : mem) + (size_t)y * (p ? pas_pag[p] : pas)) + b.x0, y, b.x0, b.x1 - b.x0);
			ceva = true;
		}
		for (int y = 0; y < h; ++y) { /* page 0: the copy first and whole, then the memory on the screen, so the kernel can only carry the same thing */
			Bucata &b = lipsa[p][y];
			if (!p && b.x1 > b.x0)
				memcpy((uint32_t *)(pag[0] + (size_t)y * pas_pag[0]) + b.x0, (uint32_t *)(mem + (size_t)y * pas) + b.x0, (size_t)(b.x1 - b.x0) * 4);
			b = Bucata{ w, 0 };
		}
		/* tests: the number of the frame in the last point of the page, so a witness outside can tell that no old page ever comes back */
		static const bool masoara = getenv("HDS_ECRAN_MASOARA") != nullptr;
		if (masoara)
			*((volatile uint32_t *)(pag[p] + (size_t)(h - 1) * pas_pag[p]) + w - 1) = 0xff000000 | (cadru & 0xffffff);
		return ceva;
	}

	/* tests: how many of some two thousand points of a page are not what they have to be; `pline` = how many are not transparent */
	int gresite(int p, int &pline) const
	{
		int n = 0;
		for (int y = h / 72; y < h; y += h / 36) {
			const uint32_t *f = (const uint32_t *)(pag[p] + (size_t)y * pas_pag[p]);
			for (int x = w / 128; x < w; x += w / 64) {
				uint32_t v = f[x], c;
				pline += v >> 24 != 0;
				puncte(&c, y, x, 1);
				n += v != c && (x < lipsa[p][y].x0 || x >= lipsa[p][y].x1);
			}
		}
		return n;
	}

	/* shows the last frame taken; called by the output thread */
	void arata()
	{
		if (cedat && !gata)
			return;
		int noua;
		unsigned cer;
		double scris;
		bool tot;
		{
			/* until the first menu, and for the wheel, small pieces: written in the page on the screen, right after a vertical blanking, before
			   the screen gets to them */
			std::unique_lock<std::mutex> l(lacat);
			if (!vazut.empty() && !gata && (rotita || (!pagina && !fundal.empty()))) {
				l.unlock();
				eHdsDrm::ecran().asteaptaStingerea();
				l.lock();
				if (rotita || !fundal.empty()) {
					rotita = true;
					intreg = false;
					umplePagina(pagina);
					return;
				}
			}
			rotita = true;
		}
		{
			std::lock_guard<std::mutex> l(lacat);
			tot = intreg;
			intreg = false;
			if (vazut.empty() && !gata)
				return;
			auto t = std::chrono::steady_clock::now();
			noua = pagina == 1 ? 2 : 1;
			cer = cereri;
			if (!umplePagina(noua))
				return;
			scris = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t).count();
		}
		schimba(noua, cer, tot ? "whole" : "", scris);
	}

	/* nothing has moved for a while: page 0, the one of /dev/fb0, is shown again, with the same picture */
	void repaus()
	{
		if (cedat) {
			oglindeste();
			return;
		}
		if (!pagina)
			return;
		unsigned cer;
		{
			std::lock_guard<std::mutex> l(lacat);
			umplePagina(0);
			cer = cereri;
		}
		schimba(0, cer, "rest", 0);
	}

	void schimba(int noua, unsigned cer, const char *fel, double scris)
	{
		static const bool masoara = getenv("HDS_ECRAN_MASOARA") != nullptr;
		int rele = 0, pline = 0;
		double de_la = 0;
		if (masoara) {
			std::lock_guard<std::mutex> l(lacat);
			rele = gresite(noua, pline);
			de_la = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - inceput).count();
		}
		auto t = std::chrono::steady_clock::now();
		if (eHdsDrm::ecran().arataPagina(noua, cer))
			pagina = noua;
		else {
			/* the change of page was refused: written where it is seen */
			std::lock_guard<std::mutex> l(lacat);
			umplePagina(pagina);
		}
		if (masoara)
			eDebug("[gSDLDC] page %d %s: taken in %.1f, written in %.1f, %.1f ms from taking to the change, change %.1f ms; filled %d, wrong %d", noua, fel,
				luat, scris, de_la, std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t).count(), pline, rele);
	}

	/* fbClass::lock and unlock, in the thread that asked */
	void preda(bool da)
	{
		std::lock_guard<std::mutex> l(lacat);
		if (da) {
			umplePagina(0); /* the program finds in /dev/fb0 what is on the screen */
			std::vector<uint32_t>().swap(al_lui);
			trecere = 0;
			fbClass::cadreStrain = 0;
			cedat = true;
			return;
		}
		cedat = false;
		if (intregi < 2)
			intregi = 2; /* whatever it left behind is written over */
	}

	/* the program that has the screen: every eighth line of what it drew, others each time; when one has changed, all of them */
	void oglindeste()
	{
		bool primul = al_lui.empty(), schimbat = primul;
		if (primul)
			al_lui.resize((size_t)w * h);
		const uint32_t *lui = (const uint32_t *)mem;
		for (int y = trecere++ & 7; y < h && !schimbat; y += 8)
			schimbat = memcmp((const uint8_t *)lui + (size_t)y * pas, al_lui.data() + (size_t)y * w, (size_t)w * 4) != 0;
		if (!schimbat)
			return;
		if (!primul)
			++fbClass::cadreStrain;
		{
			std::lock_guard<std::mutex> l(lacat);
			if (!cedat)
				return;
			for (int y = 0; y < h; ++y) {
				const uint32_t *s = (const uint32_t *)(mem + (size_t)y * pas);
				uint32_t *u = al_lui.data() + (size_t)y * w;
				if (!primul && !memcmp(s, u, (size_t)w * 4))
					continue;
				memcpy(u, s, (size_t)w * 4);
				lipseste(y, 0, w);
			}
			inceput = std::chrono::steady_clock::now();
			gata = (const uint8_t *)al_lui.data();
			pas_gata = w * 4;
			++cadru;
			rotita = false;
		}
		arata();
		std::lock_guard<std::mutex> l(lacat);
		gata = nullptr;
	}

	/* a whole frame composed in memory (video under the menu, or a menu of another size) */
	void scrieUmbra()
	{
		if (multe) {
			{
				std::lock_guard<std::mutex> l(lacat);
				intreg = true;
				gata = (const uint8_t *)umbra->pixels;
				pas_gata = umbra->pitch;
				for (int y = 0; y < h; ++y)
					lipseste(y, 0, w);
			}
			arata();
			std::lock_guard<std::mutex> l(lacat);
			for (int p = 0; p < PAGINI; ++p)
				umplePagina(p);
			gata = nullptr;
			if (!intregi)
				intregi = 1;
			return;
		}
		for (int y = 0; y < h; ++y)
			memcpy(mem + (size_t)y * pas, (const uint8_t *)umbra->pixels + (size_t)y * umbra->pitch, (size_t)w * 4);
		if (!intregi)
			intregi = 1; /* the next frame without video is written whole */
	}
};
static EcranDirect s_direct;
}

gSDLDC *gSDLDC::s_instance = nullptr;

gSDLDC::gSDLDC() : m_window(0), m_renderer(0), m_texture(0), m_screen(0), m_old_screen(0), m_texture_w(0), m_texture_h(0), m_pump(eApp, 1),
	m_video_texture(0), m_video_w(0), m_video_h(0), m_video_new(false), m_desenat_tot(true), m_doar_rotita(false), m_flip_cerut(false)
{
	s_instance = this;
	/* on the direct screen SDL has only its event queue: gamepads, keyboards and mice are read by the receiver code (rcinput, HdsControlere,
	   HdsMouseUsb) */
	bool direct = s_direct.deschide();
	if (direct && s_direct.multe) {
		int fd = open(getenv("HDS_ECRAN_FB"), O_RDWR | O_CLOEXEC);
		new fbClass(fd, s_direct.w, s_direct.h, s_direct.pas);
		fbClass::laPredare = laPredare;
	}
	if (SDL_Init(direct ? SDL_INIT_EVENTS : SDL_INIT_VIDEO) < 0) {
		eWarning("Could not initialize SDL: %s", SDL_GetError());
		return;
	}

	/* PCX1112A: controllers (SDL GameController); lack of subsystem stops nothing */
	if (!direct && SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) < 0)
		eWarning("[gSDLDC] fara controlere: %s", SDL_GetError());
	CONNECT(m_pump.recv_msg, gSDLDC::pumpEvent);

	m_surface.type = 0;
	m_surface.clut.colors = 256;
	m_surface.clut.data = new gRGB[m_surface.clut.colors]; /* gRGB() zeroes every entry */

	/* the drawing surface exists before anything can draw: created here, not in the SDL thread */
	if (direct)
		setResolution(s_direct.w, s_direct.h); /* and stays so (main/enigma.cpp): nothing is stretched by the processor before the skin is read */
	else
		setResolution(720, 576);

	m_pixmap = new gPixmap(&m_surface);

	run();
}

gSDLDC::~gSDLDC()
{
	s_instance = nullptr;
	pushEvent(EV_QUIT);
	kill();
	destroyVideo();
	SDL_Quit();
}

void gSDLDC::keyEvent(const SDL_Event &event)
{
	eSDLInputDriver *driver = eSDLInputDriver::getInstance();

	if (!driver)
		return;

	if (event.type == SDL_TEXTINPUT)
		driver->textInput(event.text.text);
	else
		driver->keyPressed(&event.key);
}

void gSDLDC::pumpEvent(const SDL_Event &event)
{
	switch (event.type) {
	case SDL_KEYDOWN:
	case SDL_KEYUP:
	case SDL_TEXTINPUT:
		keyEvent(event);
		break;
	case SDL_MOUSEBUTTONDOWN:
	case SDL_MOUSEBUTTONUP:
	case SDL_MOUSEMOTION:
	case SDL_MOUSEWHEEL:
		sdlMouseEvent(event);
		break;
	case SDL_CONTROLLERDEVICEADDED:
	case SDL_CONTROLLERDEVICEREMOVED:
	case SDL_CONTROLLERBUTTONDOWN:
	case SDL_CONTROLLERBUTTONUP:
	case SDL_CONTROLLERAXISMOTION:
		sdlControlerEvent(event);
		break;
	case SDL_QUIT:
		eDebug("SDL Quit");
		extern void quitMainloop(int exit_code);
		quitMainloop(0);
		break;
	}
}

void gSDLDC::pushEvent(enum event code, intptr_t data1, intptr_t data2)
{
	SDL_Event event;

	SDL_zero(event);
	event.type = SDL_USEREVENT;
	event.user.code = code;
	event.user.data1 = (void *)data1;
	event.user.data2 = (void *)data2;

	SDL_PushEvent(&event);
}

void gSDLDC::exec(const gOpcode *o)
{
	switch (o->opcode) {
	case gOpcode::flush:
		if (s_direct.multe) {
			std::lock_guard<std::mutex> lock(m_lock);
			if (m_screen && m_screen->w == s_direct.w && m_screen->h == s_direct.h) {
				s_direct.vedePrimulEcran();
				if (m_desenat_tot)
					s_direct.scrieMeniul((const uint8_t *)m_screen->pixels, m_screen->pitch);
				else if (!m_desenat.empty())
					s_direct.scrieMeniul((const uint8_t *)m_screen->pixels, m_screen->pitch, m_desenat.top(), m_desenat.bottom(), m_doar_rotita);
				static const char *masoara = getenv("HDS_ECRAN_MASOARA"); /* 2 = compares the whole screen each time: slow */
				if (masoara && *masoara == '2' && s_direct.uitate((const uint8_t *)m_screen->pixels, m_screen->pitch))
					eDebug("[gSDLDC] DRAWN OUTSIDE THE KNOWN PLACE: %d,%d %dx%d", m_desenat.left(), m_desenat.top(), m_desenat.width(), m_desenat.height());
				m_desenat = eRect();
				m_desenat_tot = false;
				m_doar_rotita = true;
			}
		}
		/* RBX2212A: one waiting flip shows everything drawn until it is taken (m_flip_cerut is cleared before the frame is read) */
		if (!m_flip_cerut.exchange(true))
			pushEvent(EV_FLIP);
		break;
	default:
		gDC::exec(o);
		if (s_direct.multe)
			noteazaDesenul(o->opcode);
		break;
	}
}

/* only the lines drawn in are looked at when the frame is taken: a whole screen is eight million bytes to compare */
void gSDLDC::noteazaDesenul(gOpcode::Opcode op)
{
	eRect r;
	switch (op) {
	case gOpcode::setFont:
	case gOpcode::setBackgroundColor:
	case gOpcode::setForegroundColor:
	case gOpcode::setBackgroundColorRGB:
	case gOpcode::setForegroundColorRGB:
	case gOpcode::setOffset:
	case gOpcode::setClip:
	case gOpcode::addClip:
	case gOpcode::popClip:
	case gOpcode::waitVSync:
	case gOpcode::flip:
	case gOpcode::notify:
		return;
	case gOpcode::renderText:
	case gOpcode::renderPara:
	case gOpcode::fill:
	case gOpcode::fillRegion:
	case gOpcode::clear:
	case gOpcode::blit:
	case gOpcode::line:
	case gOpcode::desenNetezit:
		m_doar_rotita = false;
		r = m_current_clip.extends;
		break;
	case gOpcode::enableSpinner:
	case gOpcode::disableSpinner:
	case gOpcode::incrementSpinner:
		r = m_spinner_pos;
		break;
	default:
		m_doar_rotita = false;
		m_desenat_tot = true;
		return;
	}
	if (!r.empty())
		m_desenat = m_desenat.empty() ? r : m_desenat | r;
}

int gSDLDC::islocked()
{
	return s_direct.cedat;
}

void gSDLDC::laPredare(bool cedat)
{
	s_direct.preda(cedat);
	if (s_instance)
		s_instance->pushEvent(EV_PREDARE);
}

void gSDLDC::setResolution(int xres, int yres)
{
	{
		std::lock_guard<std::mutex> lock(m_lock);
		if (m_screen && m_screen->w == xres && m_screen->h == yres)
			return;

		SDL_Surface *screen = SDL_CreateRGBSurfaceWithFormat(0, xres, yres, 32, SDL_PIXELFORMAT_ARGB8888);
		if (!screen) {
			eWarning("Could not create %dx%d SDL surface: %s", xres, yres, SDL_GetError());
			return;
		}
		if (m_old_screen)
			SDL_FreeSurface(m_old_screen);
		m_old_screen = m_screen;
		m_screen = screen;

		m_surface.x = m_screen->w;
		m_surface.y = m_screen->h;
		m_surface.bpp = m_screen->format->BitsPerPixel;
		m_surface.bypp = m_screen->format->BytesPerPixel;
		m_surface.stride = m_screen->pitch;
		m_surface.data = m_screen->pixels;
	}
	/* window and texture belong to the SDL thread */
	pushEvent(EV_SET_VIDEO_MODE, xres, yres);
}

/*
 * SDL thread below...
 */

void gSDLDC::destroyVideo()
{
	if (m_video_texture)
		SDL_DestroyTexture(m_video_texture);
	m_video_texture = 0;
	if (m_texture)
		SDL_DestroyTexture(m_texture);
	if (m_renderer)
		SDL_DestroyRenderer(m_renderer);
	if (m_window)
		SDL_DestroyWindow(m_window);
	if (m_screen)
		SDL_FreeSurface(m_screen);
	if (m_old_screen)
		SDL_FreeSurface(m_old_screen);
	if (s_direct.umbra)
		SDL_FreeSurface(s_direct.umbra);
	s_direct.umbra = 0;
	m_texture = 0;
	m_renderer = 0;
	m_window = 0;
	m_screen = 0;
	m_old_screen = 0;
}

/* PCX1112B (requirement 4K, Eduard 16:46): how much of the physical screen the window can take. The interface frame remains xres x yres (e.g.,
   3840x2160, skin drawn NATIVE at 4K, ScaraEcran from skin.py); the window fits the screen (same proportions), and SDL_RenderSetLogicalSize scales the
   frame within it, so 4K on a 1080p monitor is seen shrunk, not cropped. With HDS_ECRAN_INTREG=1 (HD image Satelit OS, without desktop window) the window
   is full screen at its resolution (KMS/DRM or borderless window). */
static void hdsPotrivesteFereastra(int xres, int yres, int &w, int &h, Uint32 &flags)
{
	w = xres;
	h = yres;
	flags = 0;
	const char *intreg = getenv("HDS_ECRAN_INTREG");
	if (intreg && *intreg == '1')
	{
		flags = SDL_WINDOW_FULLSCREEN_DESKTOP;
		return;
	}
	/* physical screen, for Automata on PC (Components/HdsRezolutieTv.autoPC): native 4K when the screen is 4K */
	SDL_DisplayMode dm;
	if (SDL_GetDesktopDisplayMode(0, &dm) == 0 && dm.w > 0 && dm.h > 0)
	{
		FILE *f = fopen("/tmp/hds-ecran-fizic", "w");
		if (f)
		{
			fprintf(f, "%dx%d\n", dm.w, dm.h);
			fclose(f);
		}
	}
	SDL_Rect r;
	if (SDL_GetDisplayUsableBounds(0, &r) == 0 && r.w > 0 && r.h > 0 && (xres > r.w || yres > r.h))
	{
		/* smallest scale that fits; 95% to leave room for border and bar */
		double sx = r.w * 0.95 / xres, sy = r.h * 0.95 / yres;
		double sc = sx < sy ? sx : sy;
		w = (int)(xres * sc);
		h = (int)(yres * sc);
	}
}

void gSDLDC::evSetVideoMode(int xres, int yres)
{
	std::lock_guard<std::mutex> lock(m_lock);

	if ((m_window || s_direct.activ()) && m_texture && m_texture_w == xres && m_texture_h == yres)
		return;

	if (s_direct.activ()) {
		if (!s_direct.umbra)
			s_direct.umbra = SDL_CreateRGBSurfaceWithFormat(0, s_direct.w, s_direct.h, 32, SDL_PIXELFORMAT_RGB888);
		if (!m_renderer && s_direct.umbra) {
			SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "linear");
			m_renderer = SDL_CreateSoftwareRenderer(s_direct.umbra);
		}
		if (!m_renderer) {
			eFatal("Could not create the drawing surface: %s", SDL_GetError());
			return;
		}
	} else {
	int fw, fh;
	Uint32 fflags;
	hdsPotrivesteFereastra(xres, yres, fw, fh, fflags);
	if (m_window) {
		SDL_SetWindowSize(m_window, fw, fh);
		/* a resize keeps the old corner: center again, or a 1920x1080 skin starts at 600,252 */
		SDL_SetWindowPosition(m_window, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
	} else {
		m_window = SDL_CreateWindow("HD Satelit", SDL_WINDOWPOS_UNDEFINED, SDL_WINDOWPOS_UNDEFINED,
			fw, fh, SDL_WINDOW_RESIZABLE | fflags);
		if (!m_window) {
			eFatal("Could not create SDL window: %s", SDL_GetError());
			return;
		}
		m_renderer = SDL_CreateRenderer(m_window, -1, 0);
		if (!m_renderer) {
			eFatal("Could not create SDL renderer: %s", SDL_GetError());
			return;
		}
		SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "linear");
		SDL_StartTextInput();
	}
	}

	if (m_texture)
		SDL_DestroyTexture(m_texture);
	m_texture_w = m_texture_h = 0;
	SDL_RenderSetLogicalSize(m_renderer, xres, yres);
	m_texture = SDL_CreateTexture(m_renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, xres, yres);
	if (!m_texture) {
		eFatal("Could not create SDL texture: %s", SDL_GetError());
		return;
	}
	/* transparent menu areas (alpha 0) appear black, like a screen without video */
	SDL_SetTextureBlendMode(m_texture, SDL_BLENDMODE_BLEND);
	m_texture_w = xres;
	m_texture_h = yres;
}

void gSDLDC::evFlip()
{
	m_flip_cerut = false; /* before any output: the next video frame may request a different EV_FLIP */
	std::unique_lock<std::mutex> lock(m_lock);

	/* between a resolution change and its EV_SET_VIDEO_MODE the sizes differ: skip that frame */
	if (!m_texture || !m_screen || m_screen->w != m_texture_w || m_screen->h != m_texture_h)
		return;
	if (s_direct.activ()) {
		if (!s_direct.multe)
			s_direct.vedePrimulEcran();
		bool video;
		{
			std::lock_guard<std::mutex> lv(m_video_lock);
			video = m_video_w > 0 && m_video_h > 0;
		}
		if (!video && m_screen->w == s_direct.w && m_screen->h == s_direct.h) {
			if (s_direct.multe) {
				lock.unlock(); /* the next drawing does not wait for the screen */
				s_direct.arata();
			} else
				s_direct.scrieMeniul((const uint8_t *)m_screen->pixels, m_screen->pitch);
			return;
		}
	}
	SDL_UpdateTexture(m_texture, NULL, m_screen->pixels, m_screen->pitch);
	SDL_SetRenderDrawColor(m_renderer, 0, 0, 0, 255);
	SDL_RenderClear(m_renderer);
	/* PCX1112A: video under menu, maintaining proportions (black bars); menu (alpha) is blended over it. The frame is taken under
	   its own lock, briefly: the decoder thread never waits for drawing (on a software renderer, one takes tens of ms) */
	std::vector<uint8_t> cadru;
	int vw = 0, vh = 0;
	bool cadru_nou = false;
	{
		std::lock_guard<std::mutex> lv(m_video_lock);
		vw = m_video_w;
		vh = m_video_h;
		if (m_video_new) {
			cadru.swap(m_video_frame);
			m_video_new = false;
			cadru_nou = true;
		}
	}
	if (vw > 0 && vh > 0) {
		if (m_video_texture) {
			int tw = 0, th = 0;
			SDL_QueryTexture(m_video_texture, NULL, NULL, &tw, &th);
			if (tw != vw || th != vh) {
				SDL_DestroyTexture(m_video_texture);
				m_video_texture = 0;
			}
		}
		if (!m_video_texture)
			m_video_texture = SDL_CreateTexture(m_renderer, SDL_PIXELFORMAT_IYUV, SDL_TEXTUREACCESS_STREAMING, vw, vh);
		if (m_video_texture) {
			if (cadru_nou && cadru.size() >= (size_t)vw * vh * 3 / 2) {
				const uint8_t *y = cadru.data();
				const uint8_t *u = y + (size_t)vw * vh;
				const uint8_t *v = u + (size_t)(vw / 2) * (vh / 2);
				SDL_UpdateYUVTexture(m_video_texture, NULL, y, vw, u, vw / 2, v, vw / 2);
			}
			int lw = m_texture_w, lh = m_texture_h;
			SDL_Rect r = { 0, 0, lw, lh };
			if ((long)vw * lh > (long)vh * lw) { /* wider than the screen: bars top and bottom */
				r.h = (int)((long)vh * lw / vw);
				r.y = (lh - r.h) / 2;
			} else {
				r.w = (int)((long)vw * lh / vh);
				r.x = (lw - r.w) / 2;
			}
			SDL_RenderCopy(m_renderer, m_video_texture, NULL, &r);
		}
	}
	SDL_RenderCopy(m_renderer, m_texture, NULL, NULL);
	if (s_direct.activ()) {
		SDL_RenderFlush(m_renderer);
		s_direct.scrieUmbra();
		return;
	}
	SDL_RenderPresent(m_renderer);
}

void gSDLDC::setVideoFrame(const uint8_t *i420, int w, int h)
{
	gSDLDC *d = s_instance;
	if (!d || !i420 || w <= 0 || h <= 0 || (w & 1) || (h & 1))
		return;
	{
		std::lock_guard<std::mutex> lock(d->m_video_lock);
		d->m_video_frame.assign(i420, i420 + (size_t)w * h * 3 / 2);
		d->m_video_w = w;
		d->m_video_h = h;
		d->m_video_new = true;
	}
	if (!d->m_flip_cerut.exchange(true))
		d->pushEvent(EV_FLIP);
}

void gSDLDC::clearVideoFrame()
{
	gSDLDC *d = s_instance;
	if (!d)
		return;
	{
		std::lock_guard<std::mutex> lock(d->m_video_lock);
		d->m_video_w = d->m_video_h = 0;
		d->m_video_frame.clear();
		d->m_video_new = false;
	}
	if (!d->m_flip_cerut.exchange(true))
		d->pushEvent(EV_FLIP);
}

void gSDLDC::thread()
{
	hasStarted();

	bool stop = false;
	while (!stop) {
		SDL_Event event;
		const int rabdare = s_direct.asteapta();
		if (rabdare && !SDL_WaitEventTimeout(&event, rabdare)) {
			s_direct.repaus();
			continue;
		} else if (rabdare || SDL_WaitEvent(&event)) {
			switch (event.type) {
			case SDL_KEYDOWN:
			case SDL_KEYUP:
			case SDL_TEXTINPUT:
			case SDL_QUIT:
			case SDL_MOUSEBUTTONDOWN:
			case SDL_MOUSEBUTTONUP:
			case SDL_MOUSEMOTION:
			case SDL_MOUSEWHEEL:
			case SDL_CONTROLLERDEVICEADDED:
			case SDL_CONTROLLERDEVICEREMOVED:
			case SDL_CONTROLLERBUTTONDOWN:
			case SDL_CONTROLLERBUTTONUP:
			case SDL_CONTROLLERAXISMOTION:
				m_pump.send(event);
				break;
			case SDL_WINDOWEVENT:
				if (event.window.event == SDL_WINDOWEVENT_EXPOSED || event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED)
					evFlip();
				break;
			case SDL_USEREVENT:
				switch (event.user.code) {
				case EV_SET_VIDEO_MODE:
					evSetVideoMode((int)(intptr_t)event.user.data1, (int)(intptr_t)event.user.data2);
					break;
				case EV_FLIP:
					sdlOsdShm(m_screen);
					evFlip();
					break;
				case EV_PREDARE:
					s_direct.repaus();
					break;
				case EV_QUIT:
					stop = true;
					break;
				}
				break;
			}
		}
	}
}

eAutoInitPtr<gSDLDC> init_gSDLDC(eAutoInitNumbers::graphic-1, "gSDLDC");
