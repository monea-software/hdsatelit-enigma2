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

#include <SDL.h>
#include <fcntl.h>
#include <unistd.h>
#include <cstring>
#include <cstdio>
#include <sys/mman.h>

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

gSDLDC *gSDLDC::s_instance = nullptr;

gSDLDC::gSDLDC() : m_window(0), m_renderer(0), m_texture(0), m_screen(0), m_old_screen(0), m_texture_w(0), m_texture_h(0), m_pump(eApp, 1),
	m_video_texture(0), m_video_w(0), m_video_h(0), m_video_new(false), m_flip_cerut(false)
{
	s_instance = this;
	if (SDL_Init(SDL_INIT_VIDEO) < 0) {
		eWarning("Could not initialize SDL: %s", SDL_GetError());
		return;
	}

	/* PCX1112A: controllers (SDL GameController); lack of subsystem stops nothing */
	if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) < 0)
		eWarning("[gSDLDC] fara controlere: %s", SDL_GetError());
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

	if (m_window && m_texture && m_texture_w == xres && m_texture_h == yres)
		return;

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
	std::lock_guard<std::mutex> lock(m_lock);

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
		if (SDL_WaitEvent(&event)) {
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
