/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#ifndef __lib_gdi_sdl_h
#define __lib_gdi_sdl_h

/*
 * Rewritten for SDL2.
 * Screen on PC: enigma2 draws into an ARGB8888 software surface, and the SDL thread
 * copies it into a texture and displays it in the window.
 */

#include <lib/base/thread.h>
#include <lib/gdi/gmaindc.h>

#include <SDL.h>
#include <mutex>
#include <atomic>
#include <vector>
#include <stdint.h>

class gSDLDC: public gMainDC, public eThread, public sigc::trackable
{
private:
	SDL_Window *m_window;
	SDL_Renderer *m_renderer;
	SDL_Texture *m_texture;
	SDL_Surface *m_screen;
	SDL_Surface *m_old_screen; /* freed only at the next resolution change: gRC may still draw in it */
	int m_texture_w, m_texture_h;
	std::mutex m_lock;
	void exec(const gOpcode *opcode);
	void noteazaDesenul(gOpcode::Opcode op);

	gSurface m_surface;

	eFixedMessagePump<SDL_Event> m_pump;
	void keyEvent(const SDL_Event &event);
	void pumpEvent(const SDL_Event &event);
	virtual void thread();

	enum event {
		EV_SET_VIDEO_MODE,
		EV_FLIP,
		EV_PREDARE,
		EV_QUIT,
	};

	void pushEvent(enum event code, intptr_t data1 = 0, intptr_t data2 = 0);
	void evSetVideoMode(int xres, int yres);
	void evFlip();
	void destroyVideo();

	/* PCX1112A: computer video layer (under menu): I420 frame placed by the software decoder (lib/dvb/hdspcdecoder.cpp) */
	SDL_Texture *m_video_texture;
	int m_video_w, m_video_h;       /* video texture size; 0 = no frame */
	std::vector<uint8_t> m_video_frame; /* last frame, I420 (Y, then U, then V, no padding) */
	bool m_video_new;
	std::mutex m_video_lock;        /* PCX1112A: video frame only; setVideoFrame does not wait for menu drawing (m_lock) */
	eRect m_desenat;                /* direct screen: what was drawn since the last flush */
	bool m_desenat_tot, m_doar_rotita;
	std::atomic<bool> m_flip_cerut; /* an EV_FLIP is already in the queue: no other is placed until it is taken */
	static gSDLDC *s_instance;

public:
	void setResolution(int xres, int yres);
	gSDLDC();
	virtual ~gSDLDC();
	int islocked();
	static void laPredare(bool cedat);
	/* PCX1112A: called from the decoder thread; copies the frame and requests drawing. w,h even. */
	static void setVideoFrame(const uint8_t *i420, int w, int h);
	static void clearVideoFrame();
};

#endif
