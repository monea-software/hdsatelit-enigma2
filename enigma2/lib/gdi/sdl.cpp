/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
/*
 * Rewritten for SDL2.
 */
#include <lib/gdi/sdl.h>
#include <lib/gdi/hdsrectvideo.h>
#include <lib/actions/action.h>
#include <lib/base/init.h>
#include <lib/base/init_num.h>
#include <lib/driver/rc.h>
#include <lib/driver/input_fake.h>
#include <lib/driver/rcsdl.h>
#include <lib/driver/hdsentrari.h>

#include <SDL.h>
#include <png.h>
#include <fcntl.h>
#include <unistd.h>
#include <atomic>
#include <cstring>
#include <string>
#include <vector>
#include <cctype>
#include <cstdlib>
#include <cstdio>
#include <sys/mman.h>
#include <lib/gdi/hdsfereastrapc.h>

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
		if (getenv("HDS_PROBA_CONTROLER"))
			eWarning("[gSDLDC] controler: buton SDL %d -> tasta %d", event.cbutton.button, butonTasta(event.cbutton.button));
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

#ifdef _WIN32
/* WIN1112G: proba controlerelor fara aparat: HDS_PROBA_CONTROLER="sus,jos,a,b,start,..." ataseaza un controler VIRTUAL SDL (tip game controller, harta
 * standard) si "apasa" pe rand butoanele (150 ms jos, 700 ms pauza), dupa 1 s. Fiecare apasare ajunge pe acelasi drum ca un controler real
 * (SDL_CONTROLLERBUTTONDOWN -> sdlControlerEvent -> tasta telecomenzii); jurnalul spune butonul si tasta. Fara variabila nu se intampla nimic. */
static int sdlProbaControler(void *arg)
{
	char *lista = (char *)arg;
	SDL_VirtualJoystickDesc d;
	SDL_zero(d);
	d.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
	d.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
	d.naxes = 6;
	d.nbuttons = 15;
	d.button_mask = (1u << 15) - 1;
	d.axis_mask = 0x3F;
	d.name = "HD Satelit proba controler";
	int idx = SDL_JoystickAttachVirtualEx(&d);
	SDL_Joystick *joy = idx >= 0 ? SDL_JoystickOpen(idx) : nullptr;
	eWarning("[gSDLDC] proba controler: virtual idx=%d joy=%p", idx, (void *)joy);
	if (!joy)
		return 1;
	static const struct { const char *nume; int buton; } harta[] = {
		{"a", SDL_CONTROLLER_BUTTON_A}, {"b", SDL_CONTROLLER_BUTTON_B}, {"x", SDL_CONTROLLER_BUTTON_X}, {"y", SDL_CONTROLLER_BUTTON_Y},
		{"back", SDL_CONTROLLER_BUTTON_BACK}, {"guide", SDL_CONTROLLER_BUTTON_GUIDE}, {"start", SDL_CONTROLLER_BUTTON_START},
		{"lb", SDL_CONTROLLER_BUTTON_LEFTSHOULDER}, {"rb", SDL_CONTROLLER_BUTTON_RIGHTSHOULDER},
		{"sus", SDL_CONTROLLER_BUTTON_DPAD_UP}, {"jos", SDL_CONTROLLER_BUTTON_DPAD_DOWN},
		{"stanga", SDL_CONTROLLER_BUTTON_DPAD_LEFT}, {"dreapta", SDL_CONTROLLER_BUTTON_DPAD_RIGHT},
	};
	SDL_Delay(1000);
	for (char *tok = strtok(lista, ","); tok; tok = strtok(nullptr, ",")) {
		if (!strncmp(tok, "pauza", 5)) { SDL_Delay(atoi(tok + 5)); continue; }
		for (size_t i = 0; i < sizeof(harta) / sizeof(harta[0]); ++i)
			if (!strcmp(tok, harta[i].nume)) {
				eWarning("[gSDLDC] proba controler: apas %s (buton SDL %d)", tok, harta[i].buton);
				SDL_JoystickSetVirtualButton(joy, harta[i].buton, 1);
				SDL_Delay(150);
				SDL_JoystickSetVirtualButton(joy, harta[i].buton, 0);
				SDL_Delay(700);
				break;
			}
	}
	eWarning("[gSDLDC] proba controler: gata");
	return 0;
}
#endif

static void sdlWriteFifo(const char *linie)
{
#ifdef _WIN32
	/* HD Satelit Windows: fisier obisnuit citit de pluginul EmulatorMouse (nu exista FIFO) */
	int fd = open("/tmp/e2mouse", O_WRONLY | O_APPEND | O_BINARY);
#else
	int fd = open("/tmp/e2mouse", O_WRONLY | O_NONBLOCK);
#endif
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
#ifdef _WIN32
			char linie[64];
			snprintf(linie, sizeof(linie), "mousekey %d\n", y > 0 ? KEY_VOLUMEUP : KEY_VOLUMEDOWN);
			if (y) sdlWriteFifo(linie);
#else
			if (y) sdlSendRcKey(y > 0 ? KEY_VOLUMEUP : KEY_VOLUMEDOWN);
#endif
			return;
		}
#ifdef _WIN32
		char linie[64];
		snprintf(linie, sizeof(linie), "wheel %d %d %d\n", event.wheel.mouseX, event.wheel.mouseY, -y);
		if (y) sdlWriteFifo(linie);
#else
		if (y) sdlSendRcKey(y > 0 ? KEY_UP : KEY_DOWN);
#endif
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
#ifdef _WIN32
		{
			char linie[64];
			snprintf(linie, sizeof(linie), "dreapta %d %d\n", event.button.x, event.button.y);
			sdlWriteFifo(linie);
		}
#else
		sdlSendRcKey(KEY_EXIT);
#endif
		break;
	case SDL_BUTTON_MIDDLE:
#ifdef _WIN32
		{
			char linie[64];
			snprintf(linie, sizeof(linie), "mijloc %d %d\n", event.button.x, event.button.y);
			sdlWriteFifo(linie);
		}
#else
		sdlSendRcKey(KEY_MENU);
#endif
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

static void splashPorneste(SDL_Renderer *r);
static bool hdsArePozaPornire();
static void hdsMarimeTemaPc(int &w, int &h);
static void splashOpreste(SDL_Renderer *r = nullptr, int lw = 720, int lh = 576);
static bool s_splashOn = false;
gSDLDC *gSDLDC::s_instance = nullptr;

gSDLDC::gSDLDC() : m_window(0), m_renderer(0), m_texture(0), m_screen(0), m_old_screen(0), m_texture_w(0), m_texture_h(0), m_pump(eApp, 1),
	m_video_texture(0), m_video_w(0), m_video_h(0), m_video_new(false), m_flip_cerut(false)
{
	s_instance = this;
	hdsfereastra::incarca();
#ifdef _WIN32
	/* Windows: DPI per monitor (v2), ca sistemul sa nu mareasca fereastra incetosat pe monitoarele 4K / cu scalare */
	SDL_SetHint("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2");
	/* WIN1112G: primul clic pe o fereastra neactiva actioneaza imediat (altfel SDL il inghite si omul trebuie sa dea clic de doua ori) */
	SDL_SetHint("SDL_MOUSE_FOCUS_CLICKTHROUGH", "1");
#ifdef _WIN32
	// Alt+F4 revine in interfata; numai butonul ferestrei cere iesirea din program.
	SDL_SetHint("SDL_WINDOWS_NO_CLOSE_ON_ALT_F4", "1");
#endif
#endif
	if (SDL_Init(SDL_INIT_VIDEO) < 0) {
		eWarning("Could not initialize SDL: %s", SDL_GetError());
		return;
	}

	/* PCX1112A: controllers (SDL GameController); lack of subsystem stops nothing */
	if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) < 0)
		eWarning("[gSDLDC] fara controlere: %s", SDL_GetError());
#ifdef _WIN32
	if (const char *pc = getenv("HDS_PROBA_CONTROLER")) {
		SDL_SetHint(SDL_HINT_JOYSTICK_ALLOW_BACKGROUND_EVENTS, "1");   /* proba fara fereastra activa */
		SDL_SetHint(SDL_HINT_JOYSTICK_HIDAPI, "0");
		SDL_CreateThread(sdlProbaControler, "hds-proba-controler", strdup(pc));
	}
#endif
	CONNECT(m_pump.recv_msg, gSDLDC::pumpEvent);

	m_surface.type = 0;
	m_surface.clut.colors = 256;
	m_surface.clut.data = new gRGB[m_surface.clut.colors]; /* gRGB() zeroes every entry */

	/* the drawing surface exists before anything can draw: created here, not in the SDL thread */
	setResolution(720, 576);

	m_pixmap = new gPixmap(&m_surface);

	run();
}

gSDLDC::~gSDLDC()
{
	s_instance = nullptr;
	pushEvent(EV_QUIT);
	kill();
#ifdef __linux__
	// The hdspc DirectFB backend crashes when SDL destroys the renderer
	// at final shutdown. The display thread has already stopped. Release
	// our window hooks and let process exit reclaim the backend resources.
	// Keep normal cleanup for mode changes and for all other video drivers.
	const char *driver = SDL_GetCurrentVideoDriver();
	if (driver && !SDL_strcasecmp(driver, "directfb") && !access("/etc/hdsatelit-os", F_OK))
	{
		hdsfereastra::curata();
		return;
	}
#endif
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

/*
 * Controlere (SDL GameController): crucea = sus/jos/stanga/dreapta, A = OK, B = Inapoi (EXIT), X = Meniu, Y = Info,
 * Start = Meniu, Back/Select = EPG, Guide = Meniu, umerii = canal +/- , maneta stanga = ca si crucea,
 * declansatoarele = volum +/-. Taste cu apasare si ridicare, ca la o telecomanda.
 */
[[maybe_unused]] static void sdlRcKey(int code, bool jos) /* PLO1312A: dublura veche a lui sdlRcKeyFlag, fara apel */
{
	eRCInput *input = eRCInput::getInstance();
	eRCDevice *device = input ? input->getDevice("SDL") : nullptr;
	if (!device || input->islocked())
		return;
	input->keyPressed(eRCKey(device, code, jos ? eRCKey::flagMake : eRCKey::flagBreak));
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
		pushEvent(EV_FLIP);
		break;
	default:
		gDC::exec(o);
		break;
	}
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
	hdsfereastra::curata();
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
	if (hdsfereastra::intreg)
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
	w = w * hdsfereastra::scara / 100;
	h = h * hdsfereastra::scara / 100;
}

/*
 * PUB2112A 23.12.2026: the renderer of the window is chosen here, never by SDL alone. Seen on a PC: the graphics card was full
 * (48 Windows Firewall prompts of another program kept their contexts on it), D3D11CreateDevice answered E_OUTOFMEMORY to every new
 * program, and SDL, left to choose, went on to OpenGL, where the NVIDIA driver crashes (nvoglv64.dll) instead of refusing: the program
 * did not start at all. So on Windows: Direct3D 11, Direct3D 9, then "software", which needs no card; OpenGL only when the user asks for it
 * with SDL_RENDER_DRIVER. On Linux SDL's own choice remains first ("" below), then "software".
 * The state goes to /tmp/hds-desenator ("incerc X", "merge X", "esec X", "interfata X"): from it the Windows launcher
 * (win/launcher/hdsatelit.c) knows which renderer took the program down, and starts it again without that one, HDS_DESENATOR_FARA
 * (names separated by spaces; "tot" = only software).
 */
static std::string s_desenator;

static void hdsDesenatorStare(const char *stare)
{
#ifdef _WIN32
	if (FILE *f = fopen("/tmp/hds-desenator", "w")) {
		fprintf(f, "%s %s\n", stare, s_desenator.c_str());
		fclose(f);
	}
#endif
	eDebug("[gSDLDC] desenator: %s %s", stare, s_desenator.c_str());
}

/* Without a window there is no program. On Windows eFatal writes its log and comes back (raise(SIGKILL) does nothing there): the program went on for
   ever, unseen. Code 3 = start again; the launcher leaves out the renderer named in "esec". */
static void hdsFaraFereastra()
{
#ifdef _WIN32
	TerminateProcess(GetCurrentProcess(), 3);
#endif
}

static bool hdsInLista(const char *lista, const std::string &nume)
{
	return lista && (" " + std::string(lista) + " ").find(" " + nume + " ") != std::string::npos;
}

static SDL_Renderer *hdsFaDesenator(SDL_Window *fereastra, int lw, int lh)
{
	std::vector<std::string> ordine;
	const char *fara = getenv("HDS_DESENATOR_FARA");
	const char *proba = getenv("HDS_PROBA_DESENATOR");   /* tests only: "cade:X" crashes, "nu:X" refuses, "textura:X" fails later */
#ifdef _WIN32
	if (const char *om = getenv("SDL_RENDER_DRIVER"))
		if (*om) ordine.push_back(om);
	ordine.push_back("direct3d11");
	ordine.push_back("direct3d");
#else
#ifdef __linux__
	// DirectFB accepts the IYUV texture but displays solid green on hdspc.
	// Keep an explicit renderer override and all other video drivers intact.
	const char *driver = SDL_GetCurrentVideoDriver();
	if (driver && !SDL_strcasecmp(driver, "directfb") && !access("/etc/hdsatelit-os", F_OK))
		SDL_SetHint(SDL_HINT_RENDER_DRIVER, "software");
#endif
	ordine.push_back("");
#endif
	const bool numaiSoftware = hdsInLista(fara, "tot");
	if (numaiSoftware)
		ordine.clear();
	ordine.push_back("software");
	for (size_t i = 0; i < ordine.size(); i++) {
		const std::string &nume = ordine[i];
		if (nume != "software" && hdsInLista(fara, nume))
			continue;
		int index = -1;
		for (int k = 0; !nume.empty() && k < SDL_GetNumRenderDrivers(); k++) {
			SDL_RendererInfo info;
			if (SDL_GetRenderDriverInfo(k, &info) == 0 && nume == info.name)
				index = k;
		}
		if (index < 0 && !nume.empty()) {
			eWarning("[gSDLDC] desenatorul %s nu exista aici", nume.c_str());
			continue;
		}
		s_desenator = nume.empty() ? "implicit" : nume;
		hdsDesenatorStare("incerc");
		if (hdsInLista(proba, "cade:" + s_desenator))
			*(volatile int *)0 = 1;
		SDL_Renderer *r = hdsInLista(proba, "nu:" + s_desenator) ? nullptr : SDL_CreateRenderer(fereastra, index, 0);
		/* a renderer that cannot hold the first texture is of no use either */
		SDL_Texture *t = r ? SDL_CreateTexture(r, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, lw, lh) : nullptr;
		if (t) {
			SDL_RendererInfo info;
			SDL_DestroyTexture(t);
			if (SDL_GetRendererInfo(r, &info) == 0 && info.name)
				s_desenator = info.name;
			hdsDesenatorStare("merge");
			return r;
		}
		eWarning("[gSDLDC] desenatorul %s nu porneste: %s", s_desenator.c_str(), SDL_GetError());
		if (r)
			SDL_DestroyRenderer(r);
	}
	return nullptr;
}

void gSDLDC::evSetVideoMode(int xres, int yres)
{
	std::lock_guard<std::mutex> lock(m_lock);

	if (m_window && m_texture && m_texture_w == xres && m_texture_h == yres)
		return;
	/* prima schimbare de marime dupa cea de pornire = interfata (skinul) s-a incarcat: ecranul de pornire se opreste */
	{
		static int primaL = 0;
		if (!primaL)
			primaL = xres;
		else if (xres != primaL)
			splashOpreste(m_renderer, m_texture_w ? m_texture_w : 720, m_texture_h ? m_texture_h : 576);
	}

	int fw, fh;
	Uint32 fflags;
	/* PCP1312A (Eduard 18:22): la pornire cadrul e 720x576 (4:3) pana se incarca tema; fereastra PC se face de la inceput
	   16:9, la marimea pe care o va avea tema (autoPC: 1080p/2K/4K dupa ecran), ca poza de pornire sa umple o fereastra
	   adevarata, nu una mica 4:3. Modul logic ramane xres x yres (splashOpreste se leaga de schimbarea lui). */
	int cx = xres, cy = yres;
	if (!m_window && hdsArePozaPornire())
		hdsMarimeTemaPc(cx, cy);
	hdsPotrivesteFereastra(cx, cy, fw, fh, fflags);
	if (m_window) {
		SDL_SetWindowSize(m_window, fw, fh);
		/* a resize keeps the old corner: center again, or a 1920x1080 skin starts at 600,252 */
		if (!getenv("HDS_FEREASTRA_POZITIE"))
			SDL_SetWindowPosition(m_window, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
	} else {
		/* probe automate: HDS_FEREASTRA_POZITIE="x,y" tine fereastra in afara ecranului (ex. -30000,-30000), ca sa nu incurce omul */
		int fx = SDL_WINDOWPOS_UNDEFINED, fy = SDL_WINDOWPOS_UNDEFINED;
		if (const char *fp = getenv("HDS_FEREASTRA_POZITIE"))
			sscanf(fp, "%d,%d", &fx, &fy);
		m_window = SDL_CreateWindow("HD Satelit", fx, fy,
			fw, fh, SDL_WINDOW_RESIZABLE | fflags);
		if (!m_window) {
			eFatal("Could not create SDL window: %s", SDL_GetError());
			hdsFaraFereastra();
			return;
		}
		hdsfereastra::instaleaza(m_window);
		hdsfereastra::salveaza();
		m_renderer = hdsFaDesenator(m_window, xres, yres);
		if (!m_renderer) {
			eFatal("Could not create SDL renderer: %s", SDL_GetError());
			hdsFaraFereastra();
			return;
		}
		SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "linear");
		SDL_StartTextInput();
		splashPorneste(m_renderer);
	}

	if (m_texture)
		SDL_DestroyTexture(m_texture);
	m_texture_w = m_texture_h = 0;
	SDL_RenderSetLogicalSize(m_renderer, xres, yres);
	m_texture = SDL_CreateTexture(m_renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, xres, yres);
	if (m_texture && xres > 720 && hdsInLista(getenv("HDS_PROBA_DESENATOR"), "textura:" + s_desenator)) {
		SDL_DestroyTexture(m_texture);
		m_texture = 0;
	}
	if (!m_texture) {
		hdsDesenatorStare("esec");   /* the launcher starts the program again without this renderer */
		eFatal("Could not create SDL texture: %s", SDL_GetError());
		hdsFaraFereastra();
		return;
	}
	/* transparent menu areas (alpha 0) appear black, like a screen without video */
	SDL_SetTextureBlendMode(m_texture, SDL_BLENDMODE_BLEND);
	m_texture_w = xres;
	m_texture_h = yres;
}

/*
 * Ecranul de pornire in fereastra (HD Satelit Windows): cat timp interfata nu a desenat nimic (Python incarca, 5-12 s),
 * fereastra arata poza de pornire (HDS_PORNIRE_BMP, BMP) si o bara de incarcare jos. Bara merge dupa durata pornirii
 * trecute (fisierul /etc/enigma2/hds-pornire-durata, scris la sfarsit), fara sa treaca de 97% pana apare interfata.
 * Se opreste la primul desen real al interfetei (EV_FLIP). Poza: PNG-ul de PC (hdsTexturaPc); fara ea nu face nimic (emulator, receptor).
 */
static SDL_Texture *s_splashTex = nullptr, *s_splashTex4k = nullptr;
static bool s_splashTried = false;
static Uint32 s_splashStart = 0;
static Uint32 s_splashDur = 8000;
#define HDS_PORNIRE_DURATA "/etc/enigma2/hds-pornire-durata"

/*
 * PCP1312A (Eduard 13.12.2026 18:22): pe PC poza de pornire si fundalul sunt PNG facute din SURSA siglei
 * (receptor/imagine-hdsatelit/ecran-pornire/compune-pc.py), nu din mvi: /usr/share/enigma2/pornire-pc.png (1920x1080) si
 * pornire-pc-4k.png (3840x2160); cea 4K se incarca numai pe ecranele mai mari de 2400x1350 si se deseneaza numai cand
 * fereastra (pixelii ei reali) trece de 2400x1350, altfel cea 1080p (fara micsorari mari, care fac zimti). Pozele UMPLU fereastra la orice marime
 * (se taie marginile in plus, fara benzi negre), desenate in pixelii reali ai ferestrei, cu scalare liniara, nu in cadrul
 * logic al interfetei. BMP-urile vechi (HDS_PORNIRE_BMP / HDS_FUNDAL_BMP, pornire-pc.bmp) raman numai ca rezerva.
 * Pe receptoare si in emulator fisierele nu exista: nu se deseneaza nimic.
 */
static bool hdsTerminaCu(const char *s, const char *coada)
{
	size_t n = strlen(s), m = strlen(coada);
	if (n < m) return false;
	for (size_t i = 0; i < m; i++)
		if (tolower((unsigned char)s[n - m + i]) != coada[i]) return false;
	return true;
}

static SDL_Surface *hdsIncarcaPoza(const char *cale)
{
	if (!cale || !*cale || access(cale, R_OK) != 0)
		return nullptr;
	if (hdsTerminaCu(cale, ".bmp"))
		return SDL_LoadBMP(cale);
	png_image img;
	memset(&img, 0, sizeof img);
	img.version = PNG_IMAGE_VERSION;
	if (!png_image_begin_read_from_file(&img, cale))
		return nullptr;
	img.format = PNG_FORMAT_BGRA;   /* octetii B,G,R,A = SDL_PIXELFORMAT_BGRA32 */
	SDL_Surface *su = SDL_CreateRGBSurfaceWithFormat(0, img.width, img.height, 32, SDL_PIXELFORMAT_BGRA32);
	if (!su) {
		png_image_free(&img);
		return nullptr;
	}
	if (!png_image_finish_read(&img, NULL, su->pixels, su->pitch, NULL)) {
		png_image_free(&img);
		SDL_FreeSurface(su);
		return nullptr;
	}
	return su;
}

static bool hdsEcranMare()
{
	SDL_DisplayMode dm;
	return SDL_GetDesktopDisplayMode(0, &dm) == 0 && (dm.w > 2400 || dm.h > 1350);
}

/* marimea temei pe PC, ca Components/HdsRezolutieTv.autoPC: 4K pe ecran 4K, 2K pe 2K, altfel 1080p */
static void hdsMarimeTemaPc(int &w, int &h)
{
	SDL_DisplayMode dm;
	w = 1920; h = 1080;
	if (SDL_GetDesktopDisplayMode(0, &dm) != 0)
		return;
	if (dm.w >= 3840 && dm.h >= 2160) { w = 3840; h = 2160; }
	else if (dm.w >= 2560 && dm.h >= 1440) { w = 2560; h = 1440; }
}

/* poza PC: k4 = numai <nume>-4k.png; altfel PNG-ul 1080p din sursa, apoi BMP-ul dat prin mediu, apoi BMP-ul vechi */
static SDL_Texture *hdsTexturaPc(SDL_Renderer *r, const char *nume, const char *env, const char *bmpVechi, bool k4 = false)
{
	char cale[200];
	SDL_Surface *su = nullptr;
	if (k4) {
		snprintf(cale, sizeof cale, "/usr/share/enigma2/%s-4k.png", nume);
		su = hdsIncarcaPoza(cale);
		env = nullptr;
		bmpVechi = nullptr;
	}
	else {
		snprintf(cale, sizeof cale, "/usr/share/enigma2/%s.png", nume);
		su = hdsIncarcaPoza(cale);
	}
	if (!su && env) {
		const char *e = getenv(env);
		if (e && *e) su = hdsIncarcaPoza(e);
	}
	if (!su && bmpVechi)
		su = hdsIncarcaPoza(bmpVechi);
	if (!su || !r) {
		if (su) SDL_FreeSurface(su);
		return nullptr;
	}
	SDL_Texture *t = SDL_CreateTextureFromSurface(r, su);
	SDL_FreeSurface(su);
	if (t)
		SDL_SetTextureScaleMode(t, SDL_ScaleModeBest);   /* liniar/anizotrop: fara pixeli vizibili la marire */
	return t;
}

static bool hdsArePozaPornire()
{
	const char *e = getenv("HDS_PORNIRE_BMP");
	return access("/usr/share/enigma2/pornire-pc.png", R_OK) == 0 || access("/usr/share/enigma2/pornire-pc.bmp", R_OK) == 0
		|| (e && *e && access(e, R_OK) == 0);
}

/* poza umple tot ce se vede (marginile in plus se taie), in pixelii reali ai iesirii (fereastra sau textura-tinta).
   t4k (poate lipsi) se ia cand iesirea trece de 2400x1350. Scoate cadrul logic; cel care cheama il pune la loc. */
static void hdsUmple(SDL_Renderer *r, SDL_Texture *t, SDL_Texture *t4k, int &ow, int &oh)
{
	SDL_RenderSetLogicalSize(r, 0, 0);
	ow = oh = 0;
	SDL_GetRendererOutputSize(r, &ow, &oh);
	if (t4k && (!t || ow > 2400 || oh > 1350))
		t = t4k;
	int tw = 0, th = 0;
	if (t)
		SDL_QueryTexture(t, NULL, NULL, &tw, &th);
	if (ow <= 0 || oh <= 0 || tw <= 0 || th <= 0)
		return;
	SDL_Rect s = { 0, 0, tw, th };
	if ((long long)tw * oh > (long long)th * ow) { s.w = (int)((long long)th * ow / oh); s.x = (tw - s.w) / 2; }
	else { s.h = (int)((long long)tw * oh / ow); s.y = (th - s.h) / 2; }
	SDL_RenderCopy(r, t, &s, NULL);
}

static void splashPorneste(SDL_Renderer *r)
{
	if (s_splashTried)
		return;
	s_splashTried = true;
	if (!r)
		return;
	s_splashTex = hdsTexturaPc(r, "pornire-pc", "HDS_PORNIRE_BMP", "/usr/share/enigma2/pornire-pc.bmp");
	if (hdsEcranMare())
		s_splashTex4k = hdsTexturaPc(r, "pornire-pc", nullptr, nullptr, true);
	if (!s_splashTex) {
		s_splashTex = s_splashTex4k;
		s_splashTex4k = nullptr;
	}
	if (!s_splashTex)
		return;
	if (FILE *f = fopen(HDS_PORNIRE_DURATA, "r")) {
		unsigned d = 0;
		if (fscanf(f, "%u", &d) == 1 && d >= 1000 && d <= 120000)
			s_splashDur = d;
		fclose(f);
	}
	s_splashStart = SDL_GetTicks();
	s_splashOn = true;
}

static void splashDeseneaza(SDL_Renderer *r, int lw, int lh)
{
	SDL_SetRenderDrawColor(r, 0, 0, 0, 255);
	SDL_RenderClear(r);
	int ow = 0, oh = 0;
	hdsUmple(r, s_splashTex, s_splashTex4k, ow, oh);   /* toata fereastra, in pixelii ei */
	double p = (double)(SDL_GetTicks() - s_splashStart) / (double)s_splashDur;
	if (p > 0.97) p = 0.97;
	/* bara se aseaza dupa cadrul logic al interfetei vazut in fereastra (unde scrie si semnatura „moneasoftware.com &
	   hdsatelit.com”, jos, ~91-96%), deasupra semnaturii, la 86%; poza de dedesubt umple oricum toata fereastra */
	double sc = (lw > 0 && lh > 0) ? ((double)ow / lw < (double)oh / lh ? (double)ow / lw : (double)oh / lh) : 1.0;
	int fw = lw > 0 ? (int)(lw * sc) : ow, fh = lh > 0 ? (int)(lh * sc) : oh;
	int fx = (ow - fw) / 2, fy = (oh - fh) / 2;
	int bl = fw * 6 / 10, bh = fh / 90 > 4 ? fh / 90 : 4;
	SDL_Rect fond = { fx + (fw - bl) / 2, fy + fh * 86 / 100, bl, bh };
	SDL_SetRenderDrawBlendMode(r, SDL_BLENDMODE_BLEND);
	SDL_SetRenderDrawColor(r, 255, 255, 255, 60);
	SDL_RenderFillRect(r, &fond);
	SDL_Rect plin = fond; plin.w = (int)(bl * p);
	SDL_SetRenderDrawColor(r, 255, 255, 255, 230);
	SDL_RenderFillRect(r, &plin);
	SDL_RenderSetLogicalSize(r, lw, lh);   /* meniul/semnatura de peste poza raman in cadrul logic */
}

/*
 * PCP1312A (Eduard 13.12.2026 15:49): cand nu ruleaza video (radio, meniuri fara canal, dupa oprirea unui canal), fereastra
 * PC arata acelasi fundal ca receptoarele (sigla HD Satelit pe grila albastra), nu negru. Poza: PNG-ul de PC (hdsTexturaPc,
 * vezi mai sus), rezerva HDS_FUNDAL_BMP / fundal-pc.bmp; HDS_FUNDAL=0 il opreste. Fara fisier nu face nimic.
 * „Fara video” = niciun cadru in stratul video (m_video_w 0): DVB si IPTV trec amandoua prin setVideoFrame/clearVideoFrame.
 */
static SDL_Texture *s_fundalTex = nullptr, *s_fundalTex4k = nullptr;
static bool s_fundalTried = false;

static SDL_Texture *fundalTextura(SDL_Renderer *r)
{
	if (s_fundalTried || !r)
		return s_fundalTex;
	s_fundalTried = true;
	const char *opreste = getenv("HDS_FUNDAL");
	if (opreste && !strcmp(opreste, "0"))
		return nullptr;
	/* fundal-pc*.png daca exista, altfel aceeasi poza ca la pornire (pornire-pc*.png), altfel BMP-urile vechi */
	const char *nume = "fundal-pc";
	s_fundalTex = hdsTexturaPc(r, nume, "HDS_FUNDAL_BMP", nullptr);
	if (!s_fundalTex) {
		nume = "pornire-pc";
		s_fundalTex = hdsTexturaPc(r, nume, nullptr, "/usr/share/enigma2/fundal-pc.bmp");
	}
	if (s_fundalTex && hdsEcranMare())
		s_fundalTex4k = hdsTexturaPc(r, nume, nullptr, nullptr, true);
	return s_fundalTex;
}

static void fundalDeseneaza(SDL_Renderer *r, int lw, int lh)
{
	SDL_Texture *t = fundalTextura(r);
	if (!t)
		return;
	if (SDL_GetRenderTarget(r)) {
		/* captura logica (/tmp/hds-captura-cere): tinta are chiar marimea cadrului logic; nu se atinge cadrul logic al
		   desenatorului (sdl2-compat/SDL3 il tine pe fereastra), poza umple tinta ca inainte */
		int tw = 0, th = 0;
		SDL_QueryTexture(t, NULL, NULL, &tw, &th);
		if (tw <= 0 || th <= 0 || lw <= 0 || lh <= 0)
			return;
		SDL_Rect s = { 0, 0, tw, th }, d = { 0, 0, lw, lh };
		if ((long long)tw * lh > (long long)th * lw) { s.w = (int)((long long)th * lw / lh); s.x = (tw - s.w) / 2; }
		else { s.h = (int)((long long)tw * lh / lw); s.y = (th - s.h) / 2; }
		SDL_RenderCopy(r, t, &s, &d);
		return;
	}
	int ow = 0, oh = 0;
	hdsUmple(r, t, s_fundalTex4k, ow, oh);   /* toata fereastra (si benzile din jurul cadrului logic), fara benzi negre */
	SDL_RenderSetLogicalSize(r, lw, lh);
}

static void splashDeseneaza(SDL_Renderer *r, int lw, int lh);
static void splashOpreste(SDL_Renderer *r, int lw, int lh)
{
	if (!s_splashOn)
		return;
	/* probe: HDS_PORNIRE_PAUSA_MS tine ecranul de pornire cel putin atat (pentru capturi) */
	if (const char *pz = getenv("HDS_PORNIRE_PAUSA_MS")) {
		int ms = atoi(pz);
		while (ms > 0 && (int)(SDL_GetTicks() - s_splashStart) < ms) {
			if (r && s_splashTex) { splashDeseneaza(r, lw, lh); SDL_RenderPresent(r); }
			SDL_Delay(50);
		}
	}
	s_splashOn = false;
	if (FILE *f = fopen(HDS_PORNIRE_DURATA, "w")) {
		fprintf(f, "%u\n", (unsigned)(SDL_GetTicks() - s_splashStart));
		fclose(f);
	}
}

/* tests only: with HDS_PROBA_CADRE=1, once a second the video frames received and drawn so far go to /tmp/hds-cadre ("ms received drawn") */
static std::atomic<unsigned> s_cadreVenite(0);
static void hdsNumaraCadru()
{
	static const bool cere = getenv("HDS_PROBA_CADRE") != nullptr;
	static unsigned desenate = 0;
	static Uint32 scris = 0;
	if (!cere)
		return;
	desenate++;
	if (SDL_GetTicks() - scris < 1000)
		return;
	scris = SDL_GetTicks();
	if (FILE *f = fopen("/tmp/hds-cadre", "w")) {
		fprintf(f, "%u %u %u\n", (unsigned)scris, s_cadreVenite.load(), desenate);
		fclose(f);
	}
}

void gSDLDC::evFlip()
{
	m_flip_cerut = false; /* before any output: the next video frame may request a different EV_FLIP */
	std::lock_guard<std::mutex> lock(m_lock);

	if (s_splashOn && m_renderer && s_splashTex) {
		splashDeseneaza(m_renderer, m_texture_w ? m_texture_w : 720, m_texture_h ? m_texture_h : 576);
		/* peste poza: meniul/semnatura de pe OSD (alfa), ca pe receptor */
		if (m_texture && m_screen && m_screen->w == m_texture_w && m_screen->h == m_texture_h) {
			SDL_UpdateTexture(m_texture, NULL, m_screen->pixels, m_screen->pitch);
			SDL_RenderCopy(m_renderer, m_texture, NULL, NULL);
		}
		SDL_RenderPresent(m_renderer);
		return;
	}

	/* between a resolution change and its EV_SET_VIDEO_MODE the sizes differ: skip that frame */
	if (!m_texture || !m_screen || m_screen->w != m_texture_w || m_screen->h != m_texture_h)
		return;
	SDL_UpdateTexture(m_texture, NULL, m_screen->pixels, m_screen->pitch);
	SDL_SetRenderDrawColor(m_renderer, 0, 0, 0, 255);
	SDL_RenderClear(m_renderer);
	/* PCX1112A: video under menu, maintaining proportions (black bars); menu (alpha) is blended over it. The frame is taken under
	   its own lock, briefly: the decoder thread never waits for drawing (on a software renderer, one takes tens of ms) */
	std::vector<uint8_t> cadru;
	int vw = 0, vh = 0;
	int rect[4];
	bool cadru_nou = false;
	{
		std::lock_guard<std::mutex> lv(m_video_lock);
		memcpy(rect, m_video_rect, sizeof(rect));
		vw = m_video_w;
		vh = m_video_h;
		if (m_video_new) {
			cadru.swap(m_video_frame);
			m_video_new = false;
			cadru_nou = true;
		}
	}
	auto deseneaza = [&]() {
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
				hdsVideo::Rect fit = hdsVideo::fit(rect[0], rect[1], rect[2], rect[3], m_texture_w, m_texture_h, vw, vh);
				SDL_Rect r = {fit.x, fit.y, fit.w, fit.h};
				SDL_RenderCopy(m_renderer, m_video_texture, NULL, &r);
			}
		}
		else
			fundalDeseneaza(m_renderer, m_texture_w, m_texture_h);   /* PCP1312A: fara video, fundalul receptoarelor */
		SDL_RenderCopy(m_renderer, m_texture, NULL, NULL);
	};
	deseneaza();
	/* WIN1112C: captura la rezolutia LOGICA a interfetei (ex. 3840x2160), nu cea a ferestrei de pe ecran. Se cere cu fisierul
	   /tmp/hds-captura-cere (continutul = calea BMP-ului); cadrul (video + meniu) se deseneaza intr-o textura-tinta de marimea logica. */
	if (FILE *fc = fopen("/tmp/hds-captura-cere", "rb")) {
		char cale[512] = { 0 };
		size_t n = fread(cale, 1, sizeof(cale) - 1, fc);
		fclose(fc);
		while (n && (cale[n - 1] == '\n' || cale[n - 1] == '\r' || cale[n - 1] == ' ')) cale[--n] = 0;
		/* fisierul gol = cererea inca se scrie (cel care o face il creeaza si abia apoi scrie calea): nu se sterge, se reia la urmatorul cadru */
		if (n) remove("/tmp/hds-captura-cere");
		int lw = m_texture_w, lh = m_texture_h;
		SDL_Texture *tinta = SDL_CreateTexture(m_renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_TARGET, lw, lh);
		if (!tinta && n) {
			/* desenatorul nu face textura-tinta de marimea logica: se salveaza macar interfata (OSD) la rezolutia ei nativa */
			eWarning("[gSDLDC] captura logica: %s; salvez numai interfata", SDL_GetError());
			SDL_SaveBMP(m_screen, cale);
		}
		if (tinta && n) {
			SDL_SetRenderTarget(m_renderer, tinta);
			SDL_SetRenderDrawColor(m_renderer, 0, 0, 0, 255);
			SDL_RenderClear(m_renderer);
			deseneaza();
			SDL_Surface *su = SDL_CreateRGBSurfaceWithFormat(0, lw, lh, 32, SDL_PIXELFORMAT_ARGB8888);
			if (su) {
				if (SDL_RenderReadPixels(m_renderer, NULL, SDL_PIXELFORMAT_ARGB8888, su->pixels, su->pitch) == 0)
					SDL_SaveBMP(su, cale);
				else {
					eWarning("[gSDLDC] captura logica: citirea pixelilor: %s; salvez numai interfata", SDL_GetError());
					SDL_SaveBMP(m_screen, cale);
				}
				SDL_FreeSurface(su);
			}
			SDL_SetRenderTarget(m_renderer, NULL);
		}
		if (tinta) SDL_DestroyTexture(tinta);
	}
	hdsfereastra::deseneazaPeste(m_renderer, m_texture_w, m_texture_h);
	SDL_RenderPresent(m_renderer);
	if (cadru_nou)
		hdsNumaraCadru();
	/* the first real frame of the interface is on the screen: this renderer is good */
	static bool aparut = false;
	if (!aparut && !s_splashOn) {
		aparut = true;
		hdsDesenatorStare("interfata");
	}
}

void gSDLDC::ecranIntreg(bool da)
{
	if (!m_window || da == hdsfereastra::intreg) return;
	bool precedent = hdsfereastra::intreg;
	hdsfereastra::intreg = da;
	if (SDL_SetWindowFullscreen(m_window, da ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0) != 0) {
		hdsfereastra::intreg = precedent;
		eWarning("[gSDLDC] ecran intreg: %s", SDL_GetError());
		return;
	}
	SDL_RenderSetLogicalSize(m_renderer, m_texture_w, m_texture_h);
	hdsfereastra::cadruSchimbat();
	if (!da && hdsfereastra::scaraAsteapta) {
		int w, h; Uint32 flags;
		hdsPotrivesteFereastra(m_texture_w, m_texture_h, w, h, flags);
		SDL_RestoreWindow(m_window); SDL_SetWindowSize(m_window, w, h);
		if (!getenv("HDS_FEREASTRA_POZITIE"))
			SDL_SetWindowPosition(m_window, SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED);
		hdsfereastra::scaraAsteapta = false;
	}
	hdsfereastra::salveaza();
	evFlip();
}

void gSDLDC::comenziFereastra()
{
	if (!m_window || SDL_GetTicks() - hdsfereastra::ultimaCitire < 250) return;
	hdsfereastra::ultimaCitire = SDL_GetTicks();
#ifdef _WIN32
	hdsfereastra::texte();
	if (hdsfereastra::redeseneaza) hdsfereastra::picteaza();
#endif
	/* Preia atomic lotul. O comanda noua publicata intre citire si stergere ramane pentru ticul urmator. */
	if (rename("/tmp/hds-aplicatie-comanda", "/tmp/hds-aplicatie-procesare") != 0) return;
	std::ifstream f("/tmp/hds-aplicatie-procesare");
	if (!f) { remove("/tmp/hds-aplicatie-procesare"); return; }
	std::string comenzi((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
	f.close();
	remove("/tmp/hds-aplicatie-procesare");
	if (comenzi.empty()) return;
	size_t pos = 0;
	while (pos < comenzi.size()) {
		size_t end = comenzi.find('\n', pos);
		std::string linie = comenzi.substr(pos, end == std::string::npos ? std::string::npos : end - pos);
		if (linie == "arata") {   /* WIN3012A: the icon was clicked again (receptor/linux-desktop/pachet/hdsatelit): the window comes to the front instead of a second program */
			if (SDL_GetWindowFlags(m_window) & SDL_WINDOW_MINIMIZED) SDL_RestoreWindow(m_window);
			SDL_ShowWindow(m_window); SDL_RaiseWindow(m_window);
		} else if (linie == "fullscreen=1") ecranIntreg(true);
		else if (linie == "fullscreen=0") ecranIntreg(false);
		else if (linie.compare(0, 6, "scara=") == 0) {
			hdsfereastra::scara = std::max(40, std::min(150, atoi(linie.c_str() + 6)));
			hdsfereastra::scaraAsteapta = hdsfereastra::intreg;
			if (!hdsfereastra::intreg) {
				int w, h; Uint32 flags;
				hdsPotrivesteFereastra(m_texture_w, m_texture_h, w, h, flags);
				SDL_RestoreWindow(m_window); SDL_SetWindowSize(m_window, w, h);
			}
		} else if (linie.compare(0, 6, "limba=") == 0) {
			hdsfereastra::limba = linie.substr(6);
#ifdef _WIN32
			hdsfereastra::redeseneaza = true; hdsfereastra::picteaza();
#endif
		}
		if (end == std::string::npos) break;
		pos = end + 1;
	}
	evFlip();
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
	s_cadreVenite++;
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
		int are = SDL_WaitEventTimeout(&event, s_splashOn ? 50 : 250);
		comenziFereastra();
		if (are && (event.type == SDL_KEYDOWN || event.type == SDL_KEYUP)) {
			static bool altEnter = false;
			bool enter = event.key.keysym.sym == SDLK_RETURN || event.key.keysym.sym == SDLK_KP_ENTER;
			bool full = event.key.keysym.sym == SDLK_F11 || (enter && ((event.key.keysym.mod & KMOD_ALT) || altEnter));
			if (full) {
				if (enter) altEnter = event.type == SDL_KEYDOWN;
				if (event.type == SDL_KEYDOWN && !event.key.repeat) ecranIntreg(!hdsfereastra::intreg);
				continue;
			}
		}
		if (are && (event.type == SDL_MOUSEMOTION || event.type == SDL_MOUSEBUTTONDOWN || event.type == SDL_MOUSEBUTTONUP)) {
			bool baraInainte = hdsfereastra::bara;
			if (hdsfereastra::mouse(event)) { evFlip(); continue; }
			if (baraInainte != hdsfereastra::bara) evFlip();
			if (event.type == SDL_MOUSEBUTTONDOWN && event.button.button == SDL_BUTTON_LEFT && event.button.clicks == 2) {
				ecranIntreg(!hdsfereastra::intreg); continue;
			}
		}
		if (!are && s_splashOn) {
			if (SDL_GetTicks() - s_splashStart > 60000) splashOpreste();
			evFlip(); /* bara de incarcare merge si fara evenimente */
		} else if (are) {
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
				if (event.window.event == SDL_WINDOWEVENT_LEAVE && hdsfereastra::bara && !hdsfereastra::cursorPeBara()) {
					hdsfereastra::bara = false; evFlip();
				}
				if (event.window.event == SDL_WINDOWEVENT_EXPOSED || event.window.event == SDL_WINDOWEVENT_SIZE_CHANGED)
					evFlip();
				break;
			case SDL_USEREVENT:
				if (event.user.code == hdsfereastra::comutaEvent) { ecranIntreg(!hdsfereastra::intreg); break; }
				switch (event.user.code) {
				case EV_SET_VIDEO_MODE:
					evSetVideoMode((int)(intptr_t)event.user.data1, (int)(intptr_t)event.user.data2);
					break;
				case EV_FLIP:
					sdlOsdShm(m_screen);
					evFlip();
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

bool gSDLDC::setVideoPosition(int decoder, int left, int top, int width, int height)
{
 gSDLDC *d = s_instance;
 if (!d || decoder < 0 || decoder > 1) return false;
 {
  std::lock_guard<std::mutex> lock(d->m_video_lock);
  d->m_video_rect[0] = left; d->m_video_rect[1] = top;
  d->m_video_rect[2] = width; d->m_video_rect[3] = height;
 }
 d->pushEvent(EV_FLIP);
 return true;
}
