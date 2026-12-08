/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/gui/evideo.h>
#include <lib/gui/ewidgetdesktop.h>
#include <cerrno>
#include <cstring>
#ifdef HAVE_DREAMBOX_MESON
#include <unistd.h>
#include <lib/dvb/hdsdreammeson.h>
#endif

/* HDSatelit (imaginea mica in fereastra listei de canale): ca eVideoWidget din enigma2-ul
   mai nou (lib/gui/evideo.cpp), care merge pe u57. Dupa dst_left/top/width/height se scrie si
   dst_apply=1: driverul HiSilicon are /proc/stb/vmpeg/N/dst_apply, iar nucleul din 2011 nu-l scria
   deloc. Ecranul intreg (0 0 0 0 + dst_apply) se pune la loc pe decodorul care a fost micsorat. */
static ePtr<eTimer> fullsizeTimer;
static int pendingFullsize;
static int fullsizeFailures[4] = {0, 0, 0, 0};
static const int positionRetryLimit = 3;
static const int positionRetryDelay = 100;

static bool writeVideoProc(int decoder, const char *target, int value)
{
	char filename[128];
	snprintf(filename, sizeof(filename), "/proc/stb/vmpeg/%d/dst_%s", decoder, target);
	FILE *f = fopen(filename, "w");
	if (!f)
	{
		if (!strcmp(target, "apply") && errno == ENOENT)
			return true;
		eDebug("[eVideoWidget] failed to open %s - %m", filename);
		return false;
	}
	int error = 0;
	if (fprintf(f, "%08x\n", value) < 0)
		error = errno ? errno : EIO;
	if (fclose(f) != 0 && !error)
		error = errno ? errno : EIO;
	if (error)
	{
		errno = error;
		eDebug("[eVideoWidget] failed to write %s - %m", filename);
		return false;
	}
	return true;
}

#ifdef HAVE_DREAMBOX_MESON
/* Dreambox One si Two (configure.ac: HAVE_DREAMBOX_MESON): stratul video principal si cel PiP se pun prin
   /sys/class/video/axis si axis_pip, in pixelii iesirii (dupa /sys/class/display/mode), nu prin /proc/stb/vmpeg/N/dst_*;
   lib/dvb/hdsdreammeson.h face textul. false cand fisierul lipseste (atunci se incearca /proc, ca pe celelalte). */
static bool setVideoAxis(int decoder, int left, int top, int width, int height)
{
	if (decoder > 1)
		return false;
	const char *axa = decoder == 0 ? hdsdreammeson::FISIER_AXA : hdsdreammeson::FISIER_AXA_PIP;
	if (access(axa, W_OK) != 0)
		return false;
	char mod[32] = "";
	FILE *m = fopen(hdsdreammeson::FISIER_MOD_IESIRE, "r");
	if (m)
	{
		if (!fgets(mod, sizeof(mod), m))
			mod[0] = 0;
		fclose(m);
	}
	int latime, inaltime;
	hdsdreammeson::marimeIesire(mod, latime, inaltime);
	char text[64];
	hdsdreammeson::textAxa(text, sizeof(text), left, top, width, height, latime, inaltime);
	FILE *f = fopen(axa, "w");
	if (!f)
	{
		eDebug("[eVideoWidget] failed to open %s - %m", axa);
		return false;
	}
	bool bun = fputs(text, f) >= 0;
	if (fclose(f) != 0)
		bun = false;
	eDebug("[eVideoWidget] decoder %d: %s = %s (%dx%d)%s", decoder, axa, text, latime, inaltime, bun ? "" : " failed");
	return bun;
}
#endif

/* left/top/width/height in coordonate 720x576; 0 0 0 0 = ecran intreg */
static bool setVideoPosition(int decoder, int left, int top, int width, int height)
{
	eDebug("[eVideoWidget] decoder %d: %d,%d %dx%d (720x576)%s", decoder, left, top, width, height,
		(width || height) ? "" : " ecran intreg");
#ifdef HAVE_DREAMBOX_MESON
	if (setVideoAxis(decoder, left, top, width, height))
		return true;
#endif
	if (writeVideoProc(decoder, "left", left)
		&& writeVideoProc(decoder, "top", top)
		&& writeVideoProc(decoder, "width", width)
		&& writeVideoProc(decoder, "height", height))
		return writeVideoProc(decoder, "apply", 1);
	return false;
}

void setFullsize()
{
	bool retry = false;
	for (int decoder=0; decoder < 4; ++decoder)
	{
		if (!(pendingFullsize & (1 << decoder)))
			continue;
		if (setVideoPosition(decoder, 0, 0, 0, 0))
		{
			pendingFullsize &= ~(1 << decoder);
			fullsizeFailures[decoder] = 0;
		}
		else if (++fullsizeFailures[decoder] <= positionRetryLimit)
			retry = true;
		else
		{
			pendingFullsize &= ~(1 << decoder);
			eDebug("[eVideoWidget] decoder %d: full screen restore refused after %d attempts", decoder, positionRetryLimit + 1);
		}
	}
	if (retry)
		fullsizeTimer->start(positionRetryDelay, true);
}

eVideoWidget::eVideoWidget(eWidget *parent)
	:eLabel(parent), m_fb_size(720, 576), m_state(0), m_decoder(1), m_position_retry_count(0)
{
	if (!fullsizeTimer)
	{
		fullsizeTimer = eTimer::create(eApp);
		fullsizeTimer->timeout.connect(sigc::ptr_fun(setFullsize));
	}
	m_position_retry_timer = eTimer::create(eApp);
	m_position_retry_timer->timeout.connect(sigc::mem_fun(*this, &eVideoWidget::retryPosition));
	parent->setPositionNotifyChild(1);
//	setBackgroundColor(gRGB(0xFF000000));
}

int eVideoWidget::event(int event, void *data, void *data2)
{
	switch (event)
	{
	case evtChangedPosition:
	case evtParentChangedPosition:
		m_state &= ~1;
		updatePosition(!isVisible());
		break;
	case evtChangedSize:
		m_state &= ~1;
		m_state |= 2;
		updatePosition(!isVisible());
		break;
	case evtParentVisibilityChanged:
		updatePosition(!isVisible());
		break;
	}
	return eLabel::event(event, data, data2);
}

eVideoWidget::~eVideoWidget()
{
	m_position_retry_timer->stop();
	updatePosition(1);
}

void eVideoWidget::setFBSize(eSize size)
{
	if (size == m_fb_size)
		return;
	m_fb_size = size;
	m_state &= ~(1 | 8);
	updatePosition(!isVisible());
}

void eVideoWidget::retryPosition()
{
	if (isVisible())
		updatePosition(0);
}

void eVideoWidget::updatePosition(int disable)
{
	if (disable)
	{
		m_position_retry_timer->stop();
		m_position_retry_count = 0;
	}
	if (!disable)
		m_state |= 4;

	if (disable && !(m_state & 4))
	{
//		eDebug("was not visible!");
		return;
	}

	if ((m_state & 2) != 2)
	{
//		eDebug("no size!");
		return;
	}

//	eDebug("position %d %d -> %d %d", position().x(), position().y(), size().width(), size().height());

	eRect pos(0,0,0,0);
	if (!disable)
		pos = eRect(getAbsolutePosition(), size());
	else
		m_state &= ~4;

//	eDebug("abs position %d %d -> %d %d", pos.left(), pos.top(), pos.width(), pos.height());

	if (!disable && m_state & 8 && pos == m_user_rect)
	{
//		eDebug("matched");
		return;
	}

	if (!(m_state & 1))
	{
		m_user_rect = pos;
		m_position_retry_count = 0;
		m_state |= 1;
//		eDebug("set user rect pos!");
	}

//	eDebug("m_user_rect %d %d -> %d %d", m_user_rect.left(), m_user_rect.top(), m_user_rect.width(), m_user_rect.height());

	if (!disable)
	{
		/* HDSatelit: marginile se rotunjesc la cel mai apropiat punct din 720x576 (nu se taie),
		   iar dreptunghiul NU se mai mareste cu 4% pe fiecare parte (truc de overscan din era SD): imaginea
		   iesea din chenarul ferestrei si i se taiau marginile. */
		int fbw = m_fb_size.width() > 0 ? m_fb_size.width() : 720;
		int fbh = m_fb_size.height() > 0 ? m_fb_size.height() : 576;
		eDebug("[eVideoWidget] requested rect %d,%d %dx%d framebuffer %dx%d decoder %d",
			pos.left(), pos.top(), pos.width(), pos.height(), fbw, fbh, m_decoder);
		int left = (pos.left() * 720 + fbw / 2) / fbw;
		int top = (pos.top() * 576 + fbh / 2) / fbh;
		int right = ((pos.left() + pos.width()) * 720 + fbw / 2) / fbw;
		int bottom = ((pos.top() + pos.height()) * 576 + fbh / 2) / fbh;
		left = left < 0 ? 0 : (left > 720 ? 720 : left);
		top = top < 0 ? 0 : (top > 576 ? 576 : top);
		right = right < left ? left : (right > 720 ? 720 : right);
		bottom = bottom < top ? top : (bottom > 576 ? 576 : bottom);
		pendingFullsize &= ~(1 << m_decoder);
		if (m_decoder >= 0 && m_decoder < 4)
			fullsizeFailures[m_decoder] = 0;
		if (setVideoPosition(m_decoder, left, top, right - left, bottom - top))
		{
			m_state |= 8;
			m_position_retry_count = 0;
			m_position_retry_timer->stop();
		}
		else
		{
			m_state &= ~8;
			if (++m_position_retry_count <= positionRetryLimit)
				m_position_retry_timer->start(positionRetryDelay, true);
			else
				eDebug("[eVideoWidget] decoder %d: rectangle refused after %d attempts", m_decoder, positionRetryLimit + 1);
		}
	}
	else
	{
		m_state &= ~8;
		pendingFullsize |= (1 << m_decoder);
		if (m_decoder >= 0 && m_decoder < 4)
			fullsizeFailures[m_decoder] = 0;
		fullsizeTimer->start(positionRetryDelay, true);
	}

}

void eVideoWidget::setDecoder(int decoder)
{
	if (decoder < 0 || decoder > 3)
		return;
	m_decoder = decoder;
}
