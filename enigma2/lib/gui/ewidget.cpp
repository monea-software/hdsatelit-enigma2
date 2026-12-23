/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/gui/ewidget.h>
#include <lib/gui/ewidgetdesktop.h>
#include <lib/gdi/desennetezit.h>

#include <algorithm>
#include <vector>
#include <cstdlib>
#include <ctime>
#include <atomic>

namespace
{
/* Diagnostic only: a positive sample budget, at most 2048 records. These scopes measure GUI preparation and
   submission, never the asynchronous rasterizer, framebuffer flush or ioctl. No clocks are read when disabled. */
class HdsWidgetPaintProfile
{
	const char *m_phase;
	const char *m_detail;
	bool m_enabled;
	struct timespec m_wall, m_cpu;
	static int budget()
	{
		const char *value = std::getenv("HDS_WIDGET_PROFILE");
		if (!value || !*value)
			return 0;
		char *end = 0;
		long count = std::strtol(value, &end, 10);
		return end && !*end && count > 0 ? (int)std::min(count, 2048L) : 0;
	}
	static long long us(const struct timespec &t)
	{
		return (long long)t.tv_sec * 1000000LL + t.tv_nsec / 1000;
	}
public:
	explicit HdsWidgetPaintProfile(const char *phase): m_phase(phase), m_detail("submit"), m_enabled(false)
	{
		static std::atomic<int> remaining(budget());
		int count = remaining.load();
		while (count > 0 && !remaining.compare_exchange_weak(count, count - 1)) {}
		if (count > 0)
		{
			m_enabled = true;
			clock_gettime(CLOCK_MONOTONIC, &m_wall);
			clock_gettime(CLOCK_THREAD_CPUTIME_ID, &m_cpu);
		}
	}
	void detail(const char *value) { m_detail = value; }
	~HdsWidgetPaintProfile()
	{
		if (!m_enabled)
			return;
		struct timespec wall, cpu;
		clock_gettime(CLOCK_THREAD_CPUTIME_ID, &cpu);
		clock_gettime(CLOCK_MONOTONIC, &wall);
		eDebug("[HdsWidgetPaint] phase=%s detail=%s begin_us=%lld wall_us=%lld cpu_us=%lld",
			m_phase, m_detail, us(m_wall), us(wall) - us(m_wall), us(cpu) - us(m_cpu));
	}
};

/* Only geometry is retained, never colours, parent/window pointers, contents or pixels from the video plane.
   Four entries per painting thread, radius <=128: at most 4*4*128 rectangles (32 KiB of rectangle payload).
   Large shapes use a temporary entry. The class layout and the native widget ABI stay unchanged. */
struct HdsWidgetCornerGeometry
{
	int width, height, radius, edges;
	bool valid;
	gRegion rings[4];
	HdsWidgetCornerGeometry(): width(0), height(0), radius(0), edges(0), valid(false) {}
};

template <typename Build>
const HdsWidgetCornerGeometry &hdsCornerGeometry(int w, int h, int r, int edges,
	HdsWidgetCornerGeometry &temporary, const Build &build)
{
	HdsWidgetPaintProfile profile("corner_geometry");
	if (r > 128)
	{
		profile.detail("temporary");
		build(temporary, w, h, r, edges);
		return temporary;
	}
	static thread_local HdsWidgetCornerGeometry entries[4];
	static thread_local unsigned int next = 0;
	for (int i = 0; i < 4; ++i)
		if (entries[i].valid && entries[i].width == w && entries[i].height == h &&
			entries[i].radius == r && entries[i].edges == edges)
		{
			profile.detail("hit");
			return entries[i];
		}
	profile.detail("build");
	HdsWidgetCornerGeometry &entry = entries[next++ % 4];
	build(entry, w, h, r, edges);
	return entry;
}
}

extern void dumpRegion(const gRegion &region);

eWidget::eWidget(eWidget *parent): m_animation(this), m_parent(parent ? parent->child() : 0)
{
	m_vis = 0;
	m_layer = 0;
	m_desktop = 0;
	m_have_background_color = 0;
	m_corner_radius = 0;
	m_corner_edges = RADIUS_ALL;
	m_widget_border_width = 0;
	m_widget_alphablend = 0;
	m_widget_border_color = gRGB(0, 0, 0);
	m_gradient_vertical = 1;
	m_gradient_alphablend = 0;
	m_z_position = 0;
	m_client_offset = eSize(0, 0);
	if (m_parent)
		m_vis = wVisShow;
	if (m_parent)
	{
		insertIntoParent();
		m_parent->getStyle(m_style);
	}

	m_current_focus = 0;
	m_focus_owner = 0;
	m_notify_child_on_position_change = 1;
}

void eWidget::move(ePoint pos)
{
	pos = pos + m_client_offset;
	if (m_position == pos)
		return;

			/* ?? what about native move support? */
	invalidate();

	m_position = pos;
	event(evtChangedPosition);
	if (m_notify_child_on_position_change)
		for (ePtrList<eWidget>::iterator i(m_childs.begin()); i != m_childs.end(); ++i)
			i->event(evtParentChangedPosition);
	recalcClipRegionsWhenVisible(); /* always: the widget itself moved */
		/* try native move if supported. */
	if ((m_vis & wVisShow) && ((!m_desktop) || m_desktop->movedWidget(this)))
		invalidate();
}

void eWidget::resize(eSize size)
{
		/* same strategy as with move: we first check if
		   the size changed at all, and if it did, we
		   invalidate both the old and new area. 
		   TODO: check if either the old or new area
		   fits into the other completely, and invalidate
		   only once. */
	eSize old_size = m_size;
	eSize old_offset = m_client_offset;
	m_client_size = size;
	m_client_offset = eSize(0, 0);
	event(evtWillChangeSize, &size, &m_client_offset);
	if (old_size == m_size)
		return;
	move(position() - old_offset);
	invalidate();
	event(evtChangedSize);

	if (m_notify_child_on_position_change)
		for (ePtrList<eWidget>::iterator i(m_childs.begin()); i != m_childs.end(); ++i)
			i->event(evtParentChangedPosition); /* position/size is the same here */

	recalcClipRegionsWhenVisible();	invalidate();
}

void eWidget::invalidate(const gRegion &region)
{
		/* we determine the area to redraw, and re-position this
		   area to the absolute position, and then call the
		   desktop's invalidate() with that, which adds this
		   area into the dirty region. */
	gRegion res = m_visible_with_childs;
	if (region.valid())
		res &= region;

	if (res.empty())
		return;
	eWidget *root = this;
	ePoint abspos = position();
	int target_layer = m_layer;

	while (root && !root->m_desktop)
	{
		root = root->m_parent;
		/* widget scos de pe ecran: fereastra parinte s-a inchis, dar widgetul traieste (de ex. subtitrarea tinuta de
		   serviciu, golita cu clearPage dupa inchiderea ferestrei playerului); nu e nimic de redesenat */
		if (!root)
			return;
		if (root->m_layer != -1)
			target_layer = root->m_layer;
		abspos += root->position();
	}
	res.moveBy(abspos);
//	eDebug("region to invalidate:");
//	dumpRegion(res);
	root->m_desktop->invalidate(res, this, target_layer);
}

	/* VIT2212A (22.12.2026): inside a window that is not shown, show() and hide() of a child change nothing on the screen (its
	   visible region is already empty) and are only remembered in m_vis: the regions of the whole window are made again when it is
	   shown. Without this check every one of them recalculated the clip regions of ALL the windows: at a channel change from the
	   list, the icons of the hidden bar cost ~80 ms on Zgemma H8.2H SE with the Pro theme. */
bool eWidget::insideHidden() const
{
	for (const eWidget *p = m_parent; p; p = p->m_parent)
		if (!(p->m_vis & wVisShow))
			return true;
	return false;
}

void eWidget::show()
{
	if (m_vis & wVisShow)
		return;

	m_vis |= wVisShow;
//	eDebug("show widget %p", this);
	notifyShowHide();
	if (insideHidden())
		return;

		/* TODO: optimize here to only recalc what's required. possibly merge with hide. */
	eWidget *root = this;
	ePoint abspos = position();
	int target_layer = m_layer;

	while (root && !root->m_desktop)
	{
		root = root->m_parent;
		if (!root)
		{
				/* oops: our root widget does not have a desktop associated. 
					probably somebody already erased the root, but tries some
					operations on a child window. 
									ignore them for now. */
			/* ASSERT(root); */
			return;
		}
		if (root->m_layer != -1)
			target_layer = root->m_layer;
		abspos += root->position();
	}

	root->m_desktop->recalcClipRegions(root);

	gRegion abs = m_visible_with_childs;
	abs.moveBy(abspos);
	root->m_desktop->invalidate(abs, this, target_layer);
}

void eWidget::hide()
{
		/* TODO: when hiding an upper level widget, widgets get hidden but keep the */
		/* wVisShow flag (because when the widget is shown again, the widgets must */
		/* become visible again. */
	if (!(m_vis & wVisShow))
		return;
	m_vis &= ~wVisShow;

		/* this is a workaround to the above problem. when we are in the delete phase, 
		   don't hide childs. */
	if (!(m_parent || m_desktop))
		return;
	notifyShowHide();
	if (insideHidden())
		return;

		/* TODO: optimize here to only recalc what's required. possibly merge with show. */
	eWidget *root = this;
	ePoint abspos = position();
	while (root && !root->m_desktop)
	{
		root = root->m_parent;
		if (!root)
			return;
		abspos += root->position();
	}
	ASSERT(root->m_desktop);

	gRegion abs = m_visible_with_childs;
	abs.moveBy(abspos);

	root->m_desktop->recalcClipRegions(root);
	root->m_desktop->invalidate(abs);
}

void eWidget::destruct()
{
	if (m_parent)
		m_parent->m_childs.remove(this);
	delete this;
}

void eWidget::setBackgroundColor(const gRGB &col)
{
	m_background_color = col;
	m_have_background_color = 1;
}

void eWidget::clearBackgroundColor()
{
	m_have_background_color = 0;
}

void eWidget::setCornerRadius(int radius, int edges)
{
	m_corner_radius = std::max(0, radius);
	if (edges >= 0)
		m_corner_edges = edges & RADIUS_ALL;
	invalidate();
	/* HDSatelit (THM0112B): a root window owns only its rounded shape (lib/gui/ewidgetdesktop.cpp) */
	if (!m_parent)
		recalcClipRegionsWhenVisible();
}

void eWidget::setCornerRadius(int radius)
{
	setCornerRadius(radius, -1);
}

void eWidget::setCornerEdges(int edges)
{
	m_corner_edges = edges & RADIUS_ALL;
	invalidate();
	if (!m_parent)
		recalcClipRegionsWhenVisible();
}

/* HDSatelit (THM0112B): a rounded widget with no coloured parent is the inside of a rounded root window (the window
   itself, or its child that holds the background). The window owns only its rounded shape (eWidgetDesktop::
   calcWidgetClipRegion): what is outside a corner is drawn by what is under the window. The edge pixels of the corner
   that stay with the window were blended with transparent, i.e. with the TV picture, a fringe around a dialog over
   another dialog; now they are blended with the colour under the window at that corner (the window under it, found by
   the desktop), or stay transparent when only the picture is there. Corners whose outer pixel the window owns (a
   rounded card inside a window without a colour) are left as before. */
void eWidget::hdsSubColturi(gPainter &painter)
{
	HdsWidgetPaintProfile profile("corner_submit");
	eWidget *root = this;
	ePoint abs = position();
	while (root->m_parent)
	{
		root = root->m_parent;
		abs += root->position();
	}
	if (!root->m_desktop)
		return;
	int w = m_size.width(), h = m_size.height();
	int r = std::min(m_corner_radius, std::min(w, h) / 2);
	if (r <= 0)
		return;
	/* the edge band of a corner, row by row from the outer edge: from the first pixel with its centre inside the
	   corner circle (the first one the window owns) to the first one covered fully (centre at least half a pixel
	   inside, lib/gdi/desennetezit.cpp). Only these pixels are blended with the colour under the window; the inside
	   keeps the colour of a semi-transparent window over the picture, as everywhere else in the window. */
	const auto build = [](HdsWidgetCornerGeometry &entry, int w, int h, int r, int edges)
	{
		entry.width = w; entry.height = h; entry.radius = r; entry.edges = edges;
		std::vector<int> inceput(r), plin(r);
		for (int y = 0; y < r; ++y)
		{
			float dy = (float)r - ((float)y + 0.5f), r2 = (float)r * (float)r, ri = (float)r - 0.5f;
			int x = 0;
			while (x < r && ((float)r - ((float)x + 0.5f)) * ((float)r - ((float)x + 0.5f)) + dy * dy > r2)
				++x;
			inceput[y] = x;
			while (x < r && ((float)r - ((float)x + 0.5f)) * ((float)r - ((float)x + 0.5f)) + dy * dy > ri * ri)
				++x;
			plin[y] = x;
		}
		static const int bit[4] = { RADIUS_TOP_LEFT, RADIUS_TOP_RIGHT, RADIUS_BOTTOM_LEFT, RADIUS_BOTTOM_RIGHT };
		for (int i = 0; i < 4; ++i)
		{
			gRegion inel;
			if (edges & bit[i])
				for (int k = 0; k < r; ++k)
				{
					int lat = plin[k] - inceput[k];
					if (lat <= 0)
						continue;
					int rx = (i & 1) ? w - plin[k] : inceput[k];
					int ry = (i & 2) ? h - 1 - k : k;
					inel |= gRegion(eRect(rx, ry, lat, 1));
				}
			entry.rings[i] = inel;
		}
		entry.valid = true;
	};
	HdsWidgetCornerGeometry temporary;
	const HdsWidgetCornerGeometry *geometry = 0;
	static const int bit[4] = { RADIUS_TOP_LEFT, RADIUS_TOP_RIGHT, RADIUS_BOTTOM_LEFT, RADIUS_BOTTOM_RIGHT };
	for (int i = 0; i < 4; ++i)
	{
		if (!(m_corner_edges & bit[i]))
			continue;
		int x = (i & 1) ? w - 1 : 0, y = (i & 2) ? h - 1 : 0;
		gRGB sub;
		if (!root->m_desktop->hdsCuloareSub(root, ePoint(abs.x() + x, abs.y() + y), sub))
			continue;
		if (!geometry)
			geometry = &hdsCornerGeometry(w, h, r, m_corner_edges, temporary, build);
		painter.setBackgroundColor(sub);
		const gRegion &inel = geometry->rings[i];
		painter.clip(inel);
		painter.clear();
		painter.clippop();
	}
}

void eWidget::setBackgroundGradient(const gRGB &startcolor, const gRGB &midcolor, const gRGB &endcolor, int direction, int alphablend)
{
	m_background_gradient.clear();
	m_background_gradient.push_back(startcolor);
	/* the same middle and end colour is the two colour form ("start,end,direction") */
	if (!(midcolor == endcolor))
		m_background_gradient.push_back(midcolor);
	m_background_gradient.push_back(endcolor);
	m_gradient_vertical = direction != GRADIENT_HORIZONTAL;
	m_gradient_alphablend = alphablend != 0;
	if (direction == GRADIENT_OFF)
		m_background_gradient.clear();
	invalidate();
}

void eWidget::clearBackgroundGradient()
{
	if (m_background_gradient.empty())
		return;
	m_background_gradient.clear();
	invalidate();
}

/* The gradient fills the widget (with the corner radius) through the antialiased drawing (lib/gdi/desennetezit.h).
   Under it: nothing to clear when every colour is opaque and the corners are square (each pixel is replaced); the
   background colour of the nearest parent that has one, under rounded corners and under transparent colours with
   alphablend; fully transparent otherwise, so that a transparent colour replaces what was there, as a transparent
   backgroundColor does. Text drawn afterwards blends its edges with the middle colour. */
void eWidget::paintBackgroundGradient(gPainter &painter)
{
	HdsWidgetPaintProfile profile("gradient_submit");
	const std::vector<gRGB> &g = m_background_gradient;
	bool opaque = true;
	for (std::vector<gRGB>::const_iterator i = g.begin(); i != g.end(); ++i)
		if (i->a)
			opaque = false;
	if (m_corner_radius || !opaque)
	{
		gRGB under(0, 0, 0, 255);
		if (m_corner_radius || m_gradient_alphablend)
		{
			eWidget *w = m_parent;
			while (w && (!w->m_have_background_color || w->child() != w))
				w = w->m_parent;
			if (w)
				under = w->m_background_color;
		}
		painter.setBackgroundColor(under);
		painter.clear();
	}
	gDesenNetezit forma;
	forma.forma = gDesenNetezit::dreptunghi;
	forma.x1 = size().width(); forma.y1 = size().height();
	forma.raza = m_corner_radius;
	forma.colturi = m_corner_edges;
	forma.gradient = g;
	forma.gradient_vertical = m_gradient_vertical;
	painter.desenNetezit(forma);
	gRGB middle = g[1];
	if (g.size() == 2)
		middle = gRGB((g[0].r + g[1].r + 1) / 2, (g[0].g + g[1].g + 1) / 2, (g[0].b + g[1].b + 1) / 2, (g[0].a + g[1].a + 1) / 2);
	painter.setBackgroundColor(middle);
}

void eWidget::setZPosition(int z)
{
	m_z_position = z;
	if (!m_parent)
		return;
	m_parent->m_childs.remove(this);
	insertIntoParent(); /* now at the new Z position */
}

void eWidget::setShapeFromPixmap(gPixmap *pixmap)
{
	gRegion shape;
	gSurface *s = pixmap ? pixmap->surface : 0;
	if (s && s->bpp == 32 && s->data)
	{
		int w = std::min(s->x, m_size.width()), h = std::min(s->y, m_size.height());
		for (int y = 0; y < h; ++y)
		{
			const unsigned int *row = (const unsigned int *)((const unsigned char *)s->data + y * s->stride);
			int x = 0;
			while (x < w)
			{
				while (x < w && (row[x] >> 24) < 128)
					++x;
				int start = x;
				while (x < w && (row[x] >> 24) >= 128)
					++x;
				if (x > start)
					shape |= gRegion(eRect(start, y, x - start, 1));
			}
		}
	}
	if (shape.empty())
		shape = gRegion(eRect(ePoint(0, 0), m_size));
	invalidate();
	m_clip_region = shape;
	recalcClipRegionsWhenVisible();
}

void eWidget::setTransparent(int transp)
{
	if (isTransparent() != transp)
	{
		if (transp)
			m_vis |= wVisTransparent;
		else
			m_vis &=~wVisTransparent;
		recalcClipRegionsWhenVisible();
	}
}

ePoint eWidget::getAbsolutePosition()
{
	eWidget *root = this;
	ePoint abspos = position();

	while (root && !root->m_desktop)
	{
		root = root->m_parent;
		ASSERT(root);
		abspos += root->position();
	}

	return abspos;
}

void eWidget::mayKillFocus()
{
	setFocus(0);
		/* when we have the focus, remove it first. */
	if (m_focus_owner)
		m_focus_owner->setFocus(0);
}

eWidget::~eWidget()
{
	hide();
	if (m_parent)
		m_parent->m_childs.remove(this);

	m_parent = 0;

		/* tell all childs that the parent is not anymore existing */
	ePtrList<eWidget>::iterator i(m_childs.begin());
	while (i != m_childs.end())
	{
		(*i)->parentRemoved();
		i = m_childs.erase(i);
	}
}

void eWidget::insertIntoParent()
{
	ePtrList<eWidget>::iterator i = m_parent->m_childs.begin();
	for(;;)
	{
		if ((i == m_parent->m_childs.end()) || (i->m_z_position > m_z_position))
		{
			m_parent->m_childs.insert(i, this);
			return;
		}
		++i;
	}
}

void eWidget::doPaint(gPainter &painter, const gRegion &r, int layer)
{
	if (m_visible_with_childs.empty())
		return;
	gRegion region = r, childs = r;
			/* we were in parent's space, now we are in local space */
	region.moveBy(-position());
	painter.moveOffset(position());
		/* check if there's anything for us to paint */
	if (layer == m_layer)
	{
		region &= m_visible_region;
		if (!region.empty())
		{
			painter.resetClip(region);
			event(evtPaint, &region, &painter);
			if (m_widget_border_width > 0)
				paintWidgetBorder(painter);
		}
	}

	childs.moveBy(-position());
		/* walk all childs */
	for (ePtrList<eWidget>::iterator i(m_childs.begin()); i != m_childs.end(); ++i)
		i->doPaint(painter, childs, layer);
	painter.moveOffset(-position());
}

void eWidget::setWidgetBorderWidth(int width)
{
	width = width > 0 ? width : 0;
	if (m_widget_border_width != width)
	{
		m_widget_border_width = width;
		invalidate();
	}
}

void eWidget::setWidgetBorderColor(const gRGB &color)
{
	m_widget_border_color = color;
	if (m_widget_border_width > 0)
		invalidate();
}

void eWidget::setWidgetAlphaBlend(int blend)
{
	blend = blend ? 1 : 0;
	if (m_widget_alphablend != blend)
	{
		m_widget_alphablend = blend;
		invalidate();
	}
}

void eWidget::paintWidgetBorder(gPainter &painter)
{
	/* only the band at the edges is drawn (the inside stays as the widget painted it); with rounded corners the
	   outside edge follows them, as the background does */
	int w = m_size.width(), h = m_size.height(), b = m_widget_border_width;
	if (w <= 0 || h <= 0)
		return;
	if (b * 2 >= w || b * 2 >= h)
		b = std::min(w, h) / 2;
	painter.setForegroundColor(m_widget_border_color);
	if (m_corner_radius <= 0)
	{
		painter.fill(eRect(0, 0, w, b));
		painter.fill(eRect(0, h - b, w, b));
		painter.fill(eRect(0, b, b, h - 2 * b));
		painter.fill(eRect(w - b, b, b, h - 2 * b));
		return;
	}
	gRegion band = gRegion(eRect(0, 0, w, h)) - gRegion(eRect(b, b, w - 2 * b, h - 2 * b));
	painter.clip(band);
	gDesenNetezit forma;
	forma.forma = gDesenNetezit::dreptunghi;
	forma.x0 = 0; forma.y0 = 0; forma.x1 = w; forma.y1 = h;
	forma.raza = m_corner_radius;
	forma.colturi = m_corner_edges;
	forma.culoare_pictor = 1;
	painter.desenNetezit(forma);
	painter.clippop();
}

void eWidget::recalcClipRegionsWhenVisible()
{
	eWidget *t = this;
	do
	{
		if (!(t->m_vis & wVisShow))
			break;
		if (t->m_desktop)
		{
			t->m_desktop->recalcClipRegions(t);
			break;
		}
		t = t->m_parent;
		ASSERT(t);
	} while(1);
}

void eWidget::parentRemoved()
{
	m_parent = 0;
}

int eWidget::event(int event, void *data, void *data2)
{
	switch (event)
	{
	case evtPaint:
	{
		HdsWidgetPaintProfile profile("background_submit");
		gPainter &painter = *(gPainter*)data2;
	//		eDebug("eWidget::evtPaint");
//		dumpRegion(*(gRegion*)data);
		if (!isTransparent())
		{
			if (!m_background_gradient.empty())
				paintBackgroundGradient(painter);
			else if (!m_have_background_color)
			{
				ePtr<eWindowStyle> style;
				if (!getStyle(style))
					style->paintBackground(painter, ePoint(0, 0), size());
			} else
			{
				painter.setBackgroundColor(m_background_color);
				if (!m_corner_radius && !(m_widget_alphablend && m_background_color.a))
					painter.clear();
				else
				{
					/* Refacem fundalul de sub colturi inainte de amestec. */
					eWidget *w = m_parent;
					while (w && (!w->m_have_background_color || w->child() != w))
						w = w->m_parent;
					painter.setBackgroundColor(w ? w->m_background_color : gRGB(0, 0, 0, 255));
					painter.clear();
					if (!w)
						hdsSubColturi(painter);
					gDesenNetezit forma;
					forma.forma = gDesenNetezit::dreptunghi;
					forma.x1 = size().width(); forma.y1 = size().height();
					forma.raza = m_corner_radius;
					forma.colturi = m_corner_edges;
					forma.culoare = m_background_color;
					painter.desenNetezit(forma);
					painter.setBackgroundColor(m_background_color);
				}
			}
		} else
		{
			eWidget *w = this;
			while (w && !w->m_have_background_color)
				w = w->m_parent;

			if (w)
				painter.setBackgroundColor(w->m_background_color);
		}
		break;
	}
	case evtKey:
		break;
	case evtWillChangeSize:
		m_size = *static_cast<eSize*>(data);
		break;
	case evtChangedSize:
		m_clip_region = gRegion(eRect(ePoint(0, 0),  m_size));
		break;
	case evtParentChangedPosition:
		for (ePtrList<eWidget>::iterator i(m_childs.begin()); i != m_childs.end(); ++i)
			i->event(evtParentChangedPosition);
		break;
	case evtFocusGot:
		m_focus_owner = (eWidget*)data;
		break;
	case evtFocusLost:
		m_focus_owner = 0;
		break;
	default:
		return -1;
	}
	return 0;
}

void eWidget::setFocus(eWidget *focus)
{
	if (m_current_focus)
		m_current_focus->event(evtFocusLost, this);
	m_current_focus = focus;

	if (m_current_focus)
		m_current_focus->event(evtFocusGot, this);
}

void eWidget::notifyShowHide()
{
	event(evtParentVisibilityChanged);
	for (ePtrList<eWidget>::iterator i(m_childs.begin()); i != m_childs.end(); ++i)
		i->notifyShowHide();
}
