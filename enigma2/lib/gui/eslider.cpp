/* Modificat de moneasoftware.com si hdsatelit.com, 2026 */
#include <lib/gui/eslider.h>
#include <lib/gdi/desennetezit.h>
#include <algorithm>
#include <cmath>
#include <cstring>

bool eSlider::m_gradient_enabled = true;

struct eSlider::HdsGradient
{
	int role;
	ePtr<gPixmap> ramp;
	gDesenNetezit parts[3];
	HdsGradient(int value): role(value) {}
};

void eSlider::setForegroundGradientEnabled(int enabled)
{
	// Se aplica tuturor barelor la urmatoarea redesenare.
	m_gradient_enabled = enabled != 0;
}

eSlider::eSlider(eWidget *parent)
	:eWidget(parent), m_have_border_color(false), m_have_foreground_color(false), m_is_scrollbar(false), m_have_start(false),
	m_min(0), m_max(100), m_value(0), m_start(0), m_orientation(orHorizontal),
	m_orientation_swapped(0), m_border_width(0), m_gradient_vertical(0), m_hds(0)
{
}

eSlider::~eSlider()
{
	delete m_hds;
}

void eSlider::setBackgroundPixmap(ePtr<gPixmap> &pixmap)
{
	m_background_pixmap = pixmap;
	invalidate();
}

void eSlider::setPixmap(ePtr<gPixmap> &pixmap)
{
	setPixmap(pixmap.operator->());
}

void eSlider::setPixmap(gPixmap *pixmap)
{
	m_pixmap = pixmap;
	event(evtChangedSlider);
}

void eSlider::setBorderWidth(int pixel)
{
	m_border_width=pixel;
	invalidate();
}

void eSlider::setForegroundColor(const gRGB &color)
{
	m_foreground_color = color;
	m_have_foreground_color = true;
	if (m_hds)
		prepareHdsGradient();
	invalidate();
}

void eSlider::setBorderColor(const gRGB &color)
{
	m_border_color=color;
	m_have_border_color=true;
	invalidate();
}

void eSlider::setForegroundGradient(const gRGB &first, const gRGB &last, int vertical)
{
	m_gradient.clear();
	m_gradient.push_back(first);
	m_gradient.push_back(last);
	m_gradient_vertical = vertical != 0;
	invalidate();
}

void eSlider::setForegroundGradient(const gRGB &first, const gRGB &middle, const gRGB &last, int vertical)
{
	setForegroundGradient(first, last, vertical);
	m_gradient.insert(m_gradient.begin() + 1, middle);
}

void eSlider::setHdsProgressRole(int role)
{
	if (role == HdsProgressEpg || role == HdsProgressSignal)
	{
		if (!m_hds)
			m_hds = new HdsGradient(role);
		else
			m_hds->role = role;
	}
	else
	{
		delete m_hds;
		m_hds = 0;
	}
	prepareHdsGradient();
	invalidate();
}

void eSlider::prepareHdsGradient()
{
	if (!m_hds)
		return;
	m_hds->ramp = 0;
	const bool vertical = m_orientation == orVertical;
	const int length = vertical ? size().height() : size().width();
	/* Identity colours of the default theme, with the original foreground transparency. */
	const int alpha = m_have_foreground_color ? m_foreground_color.a : 0;
	const gRGB colours[4] = { gRGB(79, 209, 139, alpha), gRGB(241, 196, 15, alpha),
		gRGB(245, 144, 45, alpha), gRGB(255, 107, 94, alpha) };
	const bool reverse = (m_hds->role == HdsProgressSignal) != (m_orientation_swapped != 0);
	const float span = length > 1 ? (length - 1) / 3.0f : 0.0f;
	for (int i = 0; i < 3; ++i)
	{
		gDesenNetezit &part = m_hds->parts[i];
		part.forma = gDesenNetezit::dreptunghi;
		part.gradient.resize(2);
		part.gradient[0] = colours[reverse ? 3 - i : i];
		part.gradient[1] = colours[reverse ? 2 - i : i + 1];
		part.gradient_vertical = vertical;
		part.gradient_lungime = span + 1.0f;
	}
	/* Bound the optional cache. Oversized widgets still use the same clipped drawing below. */
	/* gPixmap's legacy alpha blend differs from the shape rasteriser on translucent destinations.
	   Keep those rare foregrounds on the shape path, including their straight alpha. */
	if (alpha || size().width() <= 0 || size().height() <= 0 ||
		(long long)size().width() * size().height() > 2097152)
		return;
	m_hds->ramp = new gPixmap(size(), 32);
	if (!m_hds->ramp->surface || !m_hds->ramp->surface->data)
	{
		m_hds->ramp = 0;
		return;
	}
	std::memset(m_hds->ramp->surface->data, 0, m_hds->ramp->surface->stride * size().height());
	for (int i = 0; i < 3; ++i)
	{
		gDesenNetezit &part = m_hds->parts[i];
		part.x0 = part.y0 = 0;
		part.x1 = size().width(); part.y1 = size().height();
		part.raza = 0;
		part.gradient_decalaj = -i * span;
		const int begin = length <= 1 ? (i ? length : 0) : (int)std::ceil(i * span);
		const int end = length <= 1 || i == 2 ? length : (int)std::ceil((i + 1) * span);
		if (end > begin)
		{
			const eRect clip = vertical ? eRect(0, begin, size().width(), end - begin) :
				eRect(begin, 0, end - begin, size().height());
			deseneazaNetezit(m_hds->ramp->surface, gRegion(clip), ePoint(0, 0), part);
		}
	}
}

void eSlider::paintHdsGradient(gPainter &painter, const eRect &filled)
{
	if (filled.empty())
		return;  // an empty blit clip means the whole pixmap
	const bool vertical = m_orientation == orVertical;
	const int length = vertical ? size().height() : size().width();
	const float span = length > 1 ? (length - 1) / 3.0f : 0.0f;
	const float radius = std::min((float)getCornerRadius(), std::min(filled.width(), filled.height()) / 2.0f);
	const int cap = (int)std::ceil(radius);
	eRect body = vertical ? eRect(filled.left(), filled.top() + cap, filled.width(), filled.height() - 2 * cap) :
		eRect(filled.left() + cap, filled.top(), filled.width() - 2 * cap, filled.height());
	gRegion edges(filled);
	if (m_hds->ramp && !body.empty())
	{
		painter.blit(m_hds->ramp, ePoint(0, 0), body, gPainter::BT_ALPHABLEND);
		edges = edges - gRegion(body);
	}
	if (m_hds->ramp && !cap)
		return;
	/* Only the small rounded ends need rasterising again. The long ramp is immutable between resizes. */
	for (int i = 0; i < 3; ++i)
	{
		const int begin = length <= 1 ? (i ? length : 0) : (int)std::ceil(i * span);
		const int end = length <= 1 || i == 2 ? length : (int)std::ceil((i + 1) * span);
		if (end <= begin)
			continue;
		const eRect segment = vertical ? eRect(0, begin, size().width(), end - begin) :
			eRect(begin, 0, end - begin, size().height());
		const gRegion clip = edges & gRegion(segment);
		if (clip.empty())
			continue;
		gDesenNetezit &part = m_hds->parts[i];
		part.x0 = filled.left(); part.y0 = filled.top();
		part.x1 = filled.right(); part.y1 = filled.bottom();
		part.raza = radius;
		part.gradient_decalaj = (vertical ? filled.top() : filled.left()) - i * span;
		painter.clip(clip);
		painter.desenNetezit(part);
		painter.clippop();
	}
}

int eSlider::event(int event, void *data, void *data2)
{
	switch (event)
	{
	case evtPaint:
	{
		ePtr<eWindowStyle> style;

		eSize s(size());
		getStyle(style);
			/* paint background */
		eWidget::event(evtPaint, data, data2);
		if (m_background_pixmap)
			((gPainter*)data2)->blit(m_background_pixmap, ePoint(0, 0), eRect(), gPainter::BT_ALPHATEST);

		gPainter &painter = *(gPainter*)data2;

		style->setStyle(painter, eWindowStyle::styleLabel); // TODO - own style
			/* HDSatelit 0.7.4: the Scrollbar and Slider colours of the window style, when the skin gives them and the bar has
			   no colour of its own */
		gRGB style_fg, style_bg, style_border;
		int style_set = 0;
		style->sliderColors(m_is_scrollbar, style_fg, style_bg, style_border, style_set);
		if ((style_set & 2) && !hasBackgroundColor() && !m_background_pixmap)
		{
			painter.setBackgroundColor(style_bg);
			painter.clear();
		}
		if (m_have_foreground_color)
			painter.setForegroundColor(m_foreground_color);
		else if (style_set & 1)
			painter.setForegroundColor(style_fg);
		
		bool degrade = m_gradient_enabled && !m_gradient.empty();
		if (!m_pixmap && m_hds && m_gradient_enabled)
			paintHdsGradient(painter, m_currently_filled.extends);
		else if (!m_pixmap && (degrade || getCornerRadius()))
		{
			/* Round the filled part while keeping the colour interval anchored to the entire bar. */
			const eRect r = m_currently_filled.extends;
			gDesenNetezit forma;
			forma.forma = gDesenNetezit::dreptunghi;
			forma.x0 = r.left(); forma.y0 = r.top(); forma.x1 = r.right(); forma.y1 = r.bottom();
			forma.raza = getCornerRadius();
			forma.culoare_pictor = 1;
			if (m_gradient_enabled)
				forma.gradient = m_gradient;
			forma.gradient_vertical = m_gradient_vertical;
			if (degrade)
			{
				forma.gradient_lungime = m_gradient_vertical ? s.height() : s.width();
				forma.gradient_decalaj = m_gradient_vertical ? r.top() : r.left();
			}
			painter.desenNetezit(forma);
		}
		else if (!m_pixmap)
			painter.fill(m_currently_filled);
		else
			painter.blit(m_pixmap, ePoint(0, 0), m_currently_filled.extends, isTransparent() ? gPainter::BT_ALPHATEST : 0);

// border
		if (m_have_border_color)
			painter.setForegroundColor(m_border_color);
		else if (style_set & 4)
			painter.setForegroundColor(style_border);
		painter.fill(eRect(0, 0, s.width(), m_border_width));
		painter.fill(eRect(0, m_border_width, m_border_width, s.height()-m_border_width));
		painter.fill(eRect(m_border_width, s.height()-m_border_width, s.width()-m_border_width, m_border_width));
		painter.fill(eRect(s.width()-m_border_width, m_border_width, m_border_width, s.height()-m_border_width));

		return 0;
	}
	case evtChangedSlider:
	{
		int num_pix = 0, start_pix = 0;
		gRegion old_currently_filled = m_currently_filled;

		int pixsize = (m_orientation == orHorizontal) ? size().width() : size().height();

		if (m_min < m_max)
		{
			long long val_range = (long long)m_max - m_min;
			int start = std::max(m_min, std::min(m_max, m_start));
			int end = std::max(start, std::min(m_max, m_value));
			start_pix = (int)(((long long)pixsize * (start - (long long)m_min)
				+ val_range - 1) / val_range);
			int end_pix = (int)(((long long)pixsize * (end - (long long)m_min)
				+ val_range - 1) / val_range);
			num_pix = end_pix - start_pix;

			if (m_orientation_swapped)
				start_pix = pixsize - num_pix - start_pix;
		}

		if  (start_pix < 0)
		{
			num_pix += start_pix;
			start_pix = 0;
		}
		
		if (num_pix < 0)
			num_pix = 0;

		if (m_orientation == orHorizontal)
			m_currently_filled = eRect(start_pix, 0, num_pix, size().height());
		else
			m_currently_filled = eRect(0, start_pix, size().width(), num_pix);

		if (m_hds || !m_gradient.empty() || getCornerRadius())
		{
			/* Culorile si capatul rotunjit se schimba si in zona ramasa plina. */
			invalidate(old_currently_filled | m_currently_filled);
			return 0;
		}

			// redraw what *was* filled before and now isn't.
		invalidate(m_currently_filled - old_currently_filled);
			// redraw what wasn't filled before and is now.
		invalidate(old_currently_filled - m_currently_filled);
		
		return 0;
	}
	case evtChangedSize:
		eWidget::event(event, data, data2);
		if (m_hds)
			prepareHdsGradient();
		return this->event(evtChangedSlider);
	default:
		return eWidget::event(event, data, data2);
	}
}

void eSlider::setValue(int value)
{
	m_value = value;
	event(evtChangedSlider);
}

void eSlider::setStartEnd(int start, int end)
{
	m_value = end;
	m_start = start;
	m_have_start = true;
	event(evtChangedSlider);
}

void eSlider::setOrientation(int orientation, int swapped)
{
	m_orientation = orientation;
	m_orientation_swapped = swapped;
	if (m_hds)
		prepareHdsGradient();
	event(evtChangedSlider);
}

void eSlider::setRange(int min, int max)
{
	if (!m_have_start)
		m_start = min;
	m_min = min;
	m_max = max;
	event(evtChangedSlider);
}
