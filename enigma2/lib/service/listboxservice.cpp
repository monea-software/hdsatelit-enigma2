/* Modified by moneasoftware.com and hdsatelit.com, 2026 */
#include <lib/service/listboxservice.h>
#include <lib/service/service.h>
#include <lib/gdi/font.h>
#include <lib/gdi/epng.h>
#include <lib/dvb/epgcache.h>
#include <lib/dvb/pmt.h>
#include <lib/dvb/db.h>
#include <lib/python/connections.h>

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <sys/stat.h>

PyObject *eListboxServiceContent::getList()
{
	// Copies of drawn references, without moving the list cursor.
	PyObject *rows = PyList_New(0);
	if (!rows)
		return NULL;
	for (list::const_iterator row = m_list.begin(); row != m_list.end(); ++row)
	{
		PyObject *reference = New_eServiceReference(*row);
		if (!reference)
		{
			Py_DECREF(rows);
			return NULL;
		}
		int added = PyList_Append(rows, reference);
		Py_DECREF(reference);
		if (added < 0)
		{
			Py_DECREF(rows);
			return NULL;
		}
	}
	return rows;
}

// Take the count, cursor and displayed references from the same committed list.
// Only the diagnostic window crosses into Python, even for "All services".
PyObject *eListboxServiceContent::hdsServiceWindow(int limit)
{
	int total = 0, selected = -1;
	for (list::const_iterator row = m_list.begin(); row != m_list.end(); ++row)
	{
		if (row->flags & eServiceReference::isInvisible)
			continue;
		if (row == m_cursor)
			selected = total;
		++total;
	}

	// Match _fereastraLista, including the last page and an absent cursor.
	limit = std::max(0, limit);
	const int start = std::max(0, std::min(selected - limit / 3, total - limit));
	const int count = std::min(limit, total);
	PyObject *rows = PyList_New(count);
	if (!rows)
		return NULL;
	int visible = 0, copied = 0;
	for (list::const_iterator row = m_list.begin(); row != m_list.end() && copied < count; ++row)
	{
		if ((row->flags & eServiceReference::isInvisible) || visible++ < start)
			continue;
		PyObject *reference = New_eServiceReference(*row);
		if (!reference)
		{
			Py_DECREF(rows);
			return NULL;
		}
		PyList_SET_ITEM(rows, copied, reference);
		++copied;
	}
	return Py_BuildValue("(iiN)", total, selected, rows);
}

void eListboxServiceContent::addService(const eServiceReference &service, bool beforeCurrent)
{
	if (m_filling)
	{
		if (beforeCurrent && !m_fill_list.empty())
			m_fill_list.insert(m_fill_cursor, service);
		else
		{
			m_fill_list.push_back(service);
			if (m_fill_list.size() == 1)
				m_fill_cursor = m_fill_list.begin();
		}
		return;
	}
	if (beforeCurrent && m_size)
		m_list.insert(m_cursor, service);
	else
		m_list.push_back(service);
	if (m_size++)
	{
		++m_cursor_number;
		if (m_listbox)
			m_listbox->entryAdded(m_cursor_number-1);
	}
	else
	{
		m_cursor = m_list.begin();
		m_cursor_number=0;
		if (m_listbox)
			m_listbox->entryAdded(0);
	}
}

void eListboxServiceContent::removeCurrent()
{
	if (m_size && m_listbox)
	{
		if (m_cursor != m_list.end())
			m_hidden_numbered.erase(&*m_cursor);
		if (m_cursor_number == --m_size)
		{
			m_list.erase(m_cursor--);
			if (m_size)
			{
				--m_cursor_number;
				m_listbox->entryRemoved(m_cursor_number+1);
			}
			else
				m_listbox->entryRemoved(m_cursor_number);
		}
		else
		{
			m_list.erase(m_cursor++);
			m_listbox->entryRemoved(m_cursor_number);
		}
	}
}

/* HDSatelit 0.8.0 (OPT1, Eduard 28.11.2026 08:58): Components/ServiceList.hdsVarianteUnice hid the other variants of a
   channel with setCurrent (a walk from the start of the list) + removeCurrent for every hidden reference, each move
   sending selectionChanged to Python twice: in the logs sent by the receivers this held the interface thread a median
   7 s, up to 54 s (48 receivers). Here the same rows go out in a single pass: for each reference only its first row (as
   setCurrent finds it), compared with operator== through operator< (the same fields). */
int eListboxServiceContent::hdsRemoveServices(const std::string &refs)
{
	std::multiset<eServiceReference> wanted;
	size_t start = 0;
	while (start < refs.size())
	{
		size_t end = refs.find('\n', start);
		if (end == std::string::npos)
			end = refs.size();
		if (end > start)
		{
			eServiceReference ref(refs.substr(start, end - start));
			if (ref.valid())
				wanted.insert(ref);
		}
		start = end + 1;
	}
	int removed = 0;
	for (list::iterator i(m_list.begin()); i != m_list.end() && !wanted.empty(); )
	{
		std::multiset<eServiceReference>::iterator w = wanted.find(*i);
		if (w == wanted.end())
		{
			++i;
			continue;
		}
		/* the same reference twice in `refs`: the loop removed its first row twice, so the next row goes too */
		wanted.erase(w);
		if (i == m_saved_cursor)
			m_saved_cursor = m_list.end();
		m_hidden_numbered.erase(&*i);
		i = m_list.erase(i);
		++removed;
	}
	if (removed)
	{
		/* the cursor may have been on a removed row: on the first row, as FillFinished leaves it */
		m_size = m_list.size();
		m_cursor = m_list.begin();
		m_cursor_number = 0;
	}
	return removed;
}

void eListboxServiceContent::FillFinished()
{
	if (m_filling)
	{
		m_list.swap(m_fill_list);
		m_hidden_numbered.swap(m_fill_hidden);
		m_root = m_fill_root;
		m_fill_list.clear();
		m_fill_hidden.clear();
		m_picon_requests.clear();
		m_saved_cursor = m_list.end();
		m_saved_cursor_number = 0;
		m_filling = false;
	}
	m_size = m_list.size();
	cursorHome();

	if (m_listbox)
		m_listbox->entryReset();
}

void eListboxServiceContent::setRoot(const eServiceReference &root, bool justSet)
{
	m_fill_list.clear();
	m_fill_hidden.clear();
	m_fill_root = root;
	m_fill_cursor = m_fill_list.end();
	m_filling = true;
	m_lst = 0;

	if (justSet)
	{
		m_lst=0;
		return;
	}
	ASSERT(m_service_center);
	
	if (m_service_center->list(root, m_lst))
		eDebug("no list available!");
	else if (m_lst->getContent(m_fill_list))
		eDebug("getContent failed");

	/* OE-Alliance: the numbered markers are not shown while the list is not edited (setHideNumberMarker); they count in
	   the numbers of the rows after them (paint, hiddenNumberedBefore). A list without them is not changed at all. */
	if (m_hide_number_marker && m_marked.empty())
	{
		int hidden = 0;
		for (list::iterator i(m_fill_list.begin()); i != m_fill_list.end(); )
		{
			if ((i->flags & eServiceReference::isMarker) && (i->flags & eServiceReference::isNumberedMarker))
			{
				++hidden;
				i = m_fill_list.erase(i);
				continue;
			}
			if (hidden)
				m_fill_hidden[&*i] = hidden;
			++i;
		}
	}

	FillFinished();
}

/* how many numbered markers were left out before `row`: the count of the row, or of the nearest row before it that has one
   (a row added later by addService has none); 0 when nothing was left out */
int eListboxServiceContent::hiddenNumberedBefore(list::iterator row)
{
	if (m_hidden_numbered.empty())
		return 0;
	while (true)
	{
		if (row != m_list.end())
		{
			std::map<const eServiceReference*, int>::const_iterator h = m_hidden_numbered.find(&*row);
			if (h != m_hidden_numbered.end())
				return h->second;
		}
		if (row == m_list.begin())
			return 0;
		--row;
	}
}

void eListboxServiceContent::setCurrent(const eServiceReference &ref)
{
	int index=0;
	for (list::iterator i(m_list.begin()); i != m_list.end(); ++i, ++index)
		if ( *i == ref )
		{
			m_cursor = i;
			m_cursor_number = index;
			break;
		}
	if (m_listbox)
		m_listbox->moveSelectionTo(index);
}

void eListboxServiceContent::getCurrent(eServiceReference &ref)
{
	if (cursorValid())
		ref = *m_cursor;
	else
		ref = eServiceReference();
}

int eListboxServiceContent::getNextBeginningWithChar(char c)
{
//	printf("Char: %c\n", c);
	int index=0;
	for (list::iterator i(m_list.begin()); i != m_list.end(); ++i, ++index)
	{
		std::string text;
		ePtr<iStaticServiceInformation> service_info;
		m_service_center->info(*i, service_info);
		service_info->getName(*i, text);
//		printf("%c\n", text.c_str()[0]);
		int idx=0;
		int len=text.length();
		while ( idx <= len )
		{
			char cc = text[idx++];
			if ( cc >= 33 && cc < 127)
			{
				if (cc == c)
					return index;
				break;
			}
		}
	}
	return 0;
}

int eListboxServiceContent::getPrevMarkerPos()
{
	if (!m_listbox)
		return 0;
	list::iterator i(m_cursor);
	int index = m_cursor_number;
	while (index)
	{
		--i;
		--index;
		if (i->flags & eServiceReference::isMarker)
			break;
	}
	return index;
}

int eListboxServiceContent::getNextMarkerPos()
{
	if (!m_listbox)
		return 0;
	list::iterator i(m_cursor);
	int index = m_cursor_number;
	while (index < (m_size-1))
	{
		++i;
		++index;
		if (i->flags & eServiceReference::isMarker)
			break;
	}
	return index;
}

void eListboxServiceContent::initMarked()
{
	m_marked.clear();
}

void eListboxServiceContent::addMarked(const eServiceReference &ref)
{
	m_marked.insert(ref);
	if (m_listbox)
		m_listbox->entryChanged(lookupService(ref));
}

void eListboxServiceContent::removeMarked(const eServiceReference &ref)
{
	m_marked.erase(ref);
	if (m_listbox)
		m_listbox->entryChanged(lookupService(ref));
}

int eListboxServiceContent::isMarked(const eServiceReference &ref)
{
	return m_marked.find(ref) != m_marked.end();
}

/* the whole list is repainted (as setIgnoreService does): lookupService does not search, so entryChanged would not
   find the row */
void eListboxServiceContent::clearRecorded()
{
	if (m_recorded.empty())
		return;
	m_recorded.clear();
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::addRecorded(const eServiceReference &ref)
{
	if (!m_recorded.insert(ref).second)
		return;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

int eListboxServiceContent::isRecorded(const eServiceReference &ref)
{
	return m_recorded.find(ref) != m_recorded.end();
}

/* like the recorded services: the whole list is repainted when the set changes */
void eListboxServiceContent::clearStreamed()
{
	if (m_streamed.empty())
		return;
	m_streamed.clear();
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::addStreamed(const eServiceReference &ref)
{
	if (!m_streamed.insert(ref).second)
		return;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

int eListboxServiceContent::isStreamed(const eServiceReference &ref)
{
	return m_streamed.find(ref) != m_streamed.end();
}

void eListboxServiceContent::setStreamedLabel(const std::string &label)
{
	if (m_streamed_label == label)
		return;
	m_streamed_label = label;
	if (!m_streamed.empty() && m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::markedQueryStart()
{
	m_marked_iterator = m_marked.begin();
}

int eListboxServiceContent::markedQueryNext(eServiceReference &ref)
{
	if (m_marked_iterator == m_marked.end())
		return -1;
	ref = *m_marked_iterator++;
	return 0;
}

void eListboxServiceContent::invalidateService(const eServiceReference &ref)
{
	if (!m_listbox)
		return;
	int index = 0;
	for (list::const_iterator row = m_list.begin(); row != m_list.end(); ++row, ++index)
		if (*row == ref)
		{
			m_listbox->entryChanged(index);
		}
}

int eListboxServiceContent::lookupService(const eServiceReference &ref)
{
		/* shortcut for cursor */
	if (ref == *m_cursor)
		return m_cursor_number;
		/* otherwise, search in the list.. */
	int index = 0;
	for (list::const_iterator i(m_list.begin()); i != m_list.end(); ++i, ++index);
	
		/* this is ok even when the index was not found. */
	return index;
}

void eListboxServiceContent::setVisualMode(int mode)
{
	for (int i=0; i < celElements; ++i)
	{
		m_element_position[i] = eRect();
		m_element_font[i] = 0;
	}

	m_visual_mode = mode;

	if (m_visual_mode == visModeSimple)
	{
		m_element_position[celServiceName] = eRect(ePoint(0, 0), m_itemsize);
		m_element_font[celServiceName] = new gFont("Regular", 23);
	}
}

void eListboxServiceContent::setElementPosition(int element, eRect where)
{
	if ((element >= 0) && (element < celElements))
		m_element_position[element] = where;
}

void eListboxServiceContent::setElementFont(int element, gFont *font)
{
	if ((element >= 0) && (element < celElements))
		m_element_font[element] = font;
}

void eListboxServiceContent::setPixmap(int type, ePtr<gPixmap> &pic)
{
	if ((type >=0) && (type < picElements))
		m_pixmaps[type] = pic;
}

void eListboxServiceContent::sort()
{
	if (m_filling)
	{
		if (!m_lst)
			m_service_center->list(m_fill_root, m_lst);
		if (m_lst)
			m_fill_list.sort(iListableServiceCompare(m_lst));
		m_fill_cursor = m_fill_list.begin();
		return;
	}
	if (!m_lst)
		m_service_center->list(m_root, m_lst);
	if (m_lst)
	{
		/* ServiceList sorts after every fill; a bouquet ("ORDER BY bouquet") keeps its order, and with it the counts of the
		   left out numbered markers (the rows keep their addresses in a std::list). Only an order that changes drops them. */
		std::vector<const eServiceReference*> before;
		for (list::const_iterator i(m_list.begin()); i != m_list.end(); ++i)
			before.push_back(&*i);
		m_list.sort(iListableServiceCompare(m_lst));
		bool changed = false;
		if (!before.empty())
		{
			size_t k = 0;
			for (list::const_iterator i(m_list.begin()); i != m_list.end(); ++i, ++k)
				if (before[k] != &*i)
				{
					changed = true;
					m_hidden_numbered.clear();
					break;
				}
		}
		if (!changed && m_cursor_number == 0)
			return;
			/* FIXME: is this really required or can we somehow keep the current entry? */
		cursorHome();
		if (m_listbox)
			m_listbox->entryReset();
	}
}

DEFINE_REF(eListboxServiceContent);

eListboxServiceContent::eListboxServiceContent()
	:m_visual_mode(visModeSimple), m_progressbar_height(6), m_progressbar_border_width(1), m_filling(false), m_size(0), m_current_marked(false), m_numberoffset(0), m_hide_number_marker(false), m_itemheight(25), m_service_marks(0), m_progress_percent(false), m_name_centered(false), m_picon_scale(100), m_info_column(0), m_column_width(0), m_picons_enabled(false), m_picon_clock(0)
{
	memset(m_color_set, 0, sizeof(m_color_set));
	cursorHome();
	eServiceCenter::getInstance(m_service_center);
}

void eListboxServiceContent::addPiconPath(const std::string &path)
{
	if (path.empty())
		return;
	std::string normalized = path.back() == '/' ? path : path + '/';
	if (std::find(m_picon_paths.begin(), m_picon_paths.end(), normalized) == m_picon_paths.end())
	{
		m_picon_paths.push_back(normalized);
		invalidatePicons();
	}
}

eListboxServiceContent::~eListboxServiceContent()
{
	if (Py_IsInitialized())
	{
		Py_XDECREF(m_picon_resolver);
		Py_XDECREF(m_event_title_func);
		Py_XDECREF(m_template_build);
	}
}

/* the row of a serviceList template: an eListboxPythonMultiContent that draws one entry (the one Python built), with the
   local style (colours, selection) of this list; the list itself and its cursor are not touched */
class hdsRandSablon: public eListboxPythonMultiContent
{
public:
	void pune(eListbox *listbox, ePyObject rand, const eSize &size)
	{
		m_listbox = listbox;
		Py_XDECREF(m_list);
		m_list = PyList_New(1);
		Py_INCREF(rand);
		PyList_SET_ITEM(static_cast<PyObject*>(m_list), 0, rand);
		m_cursor = 0;
		m_itemsize = size;
	}
	void goleste()
	{
		Py_XDECREF(m_list);
		m_list = ePyObject();
		m_listbox = 0;
	}
};

void eListboxServiceContent::setEventTitleFunc(ePyObject func)
{
	ePyObject next = (func && PyCallable_Check(func)) ? func : ePyObject();
	Py_XINCREF(next);
	Py_XDECREF(m_event_title_func);
	m_event_title_func = next;
}

void eListboxServiceContent::setTemplateBuildFunc(ePyObject func)
{
	Py_XDECREF(m_template_build);
	m_template_build = (func && PyCallable_Check(func)) ? func : ePyObject();
	Py_XINCREF(m_template_build);
	if (m_template_build && !m_template_row)
		m_template_row = new hdsRandSablon();
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setTemplateFont(int index, gFont *font)
{
	if (!m_template_row)
		m_template_row = new hdsRandSablon();
	m_template_row->setFont(index, font);
}

bool eListboxServiceContent::paintTemplateRow(gPainter &painter, eWindowStyle &style, const ePoint &offset, int selected, int marked)
{
	const eServiceReference &ref = *m_cursor;
	bool isMarker = ref.flags & eServiceReference::isMarker;
	bool isFolder = ref.flags & eServiceReference::isDirectory;
	bool isPlayable = !(isFolder || isMarker);
	int flags = (selected ? rowSelected : 0) | (marked ? rowMarked : 0) | (isMarker ? rowMarker : 0) |
		((ref.flags & eServiceReference::isNumberedMarker) ? rowNumberedMarker : 0) | (isPlayable ? rowPlayable : 0) |
		(isFolder ? rowFolder : 0);
	if (isPlayable)
	{
		if (isRecorded(ref))
			flags |= rowRecorded;
		if (isStreamed(ref))
			flags |= rowStreamed;
		if (!marked && m_is_playable_ignore.valid())
		{
			ePtr<iStaticServiceInformation> service_info;
			m_service_center->info(ref, service_info);
			if (service_info && !service_info->isPlayable(ref, m_is_playable_ignore))
				flags |= rowNotAvailable;
		}
	}
	ePyObject args = PyTuple_New(3);
	PyTuple_SET_ITEM(static_cast<PyObject*>(args), 0, NEW_eServiceReference(ref));
	PyTuple_SET_ITEM(static_cast<PyObject*>(args), 1, PyLong_FromLong(flags));
	PyTuple_SET_ITEM(static_cast<PyObject*>(args), 2, PyUnicode_FromString(numberText().c_str()));
	ePyObject rand = PyObject_CallObject(m_template_build, args);
	Py_DECREF(args);
	if (!rand || !PyList_Check(rand))
	{
		if (PyErr_Occurred())
			PyErr_Print();
		Py_XDECREF(rand);
		return false;  /* the classic row */
	}
	hdsRandSablon *r = static_cast<hdsRandSablon*>(m_template_row.operator->());
	r->pune(m_listbox, rand, m_itemsize);
	Py_DECREF(rand);
	r->paint(painter, style, offset, selected);
	r->goleste();
	return true;
}

/* the number of the row under the cursor, as in the number column: the operator's number (setRefNumber) or the place in
   the list, the markers not counted and the numbered markers counted (OE-Alliance); "" for a marker without number */
std::string eListboxServiceContent::numberText()
{
	if ((m_cursor->flags & eServiceReference::isMarker) && !(m_cursor->flags & eServiceReference::isNumberedMarker))
		return "";
	char bla[12];
	if (!m_ref_numbers.empty())
	{
		std::map<eServiceReference, int>::const_iterator rn = m_ref_numbers.find(*m_cursor);
		if (rn == m_ref_numbers.end())
			return "";
		snprintf(bla, sizeof(bla), "%d", rn->second);
		return bla;
	}
	int markers_before = 0;
	list::iterator tmp = m_cursor;
	while (tmp != m_list.begin())
	{
		--tmp;
		if ((tmp->flags & eServiceReference::isMarker) && !(tmp->flags & eServiceReference::isNumberedMarker))
			++markers_before;
	}
	snprintf(bla, sizeof(bla), "%d", m_numberoffset + m_cursor_number + 1 - markers_before + hiddenNumberedBefore(m_cursor));
	return bla;
}

void eListboxServiceContent::setPiconResolver(ePyObject resolver)
{
	ePyObject next;
	if (resolver && (PyObject*)resolver != Py_None && PyCallable_Check(resolver))
		next = resolver;
	Py_XINCREF(next);
	Py_XDECREF(m_picon_resolver);
	m_picon_resolver = next;
	invalidatePicons();
}

void eListboxServiceContent::setPiconsEnabled(bool enabled)
{
	if (m_picons_enabled == enabled)
		return;
	m_picons_enabled = enabled;
	invalidatePicons();
}

void eListboxServiceContent::invalidatePicons()
{
	invalidatePicons(true);
}

void eListboxServiceContent::invalidatePicons(bool repaint)
{
	m_picon_cache.clear();
	/* HDS can refresh template rows locally; other callers keep the full notification. */
	if (repaint && m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

std::string eListboxServiceContent::takePiconRequests()
{
	std::string result;
	for (const auto &ref : m_picon_requests)
		result += ref + '\n';
	m_picon_requests.clear();
	return result;
}

/* The native decoders allocate their surface before returning. Check the file header FIRST,
   also for manually installed picons: a small compressed image can claim a huge surface. */
static bool hdsSmallPicon(const std::string &file, bool png)
{
	FILE *in = fopen(file.c_str(), "rb");
	if (!in)
		return false;
	unsigned char b[24];
	bool valid = false;
	if (png)
	{
		if (fread(b, 1, sizeof(b), in) == sizeof(b) && !memcmp(b, "\x89PNG\r\n\x1a\n", 8)
			&& b[8] == 0 && b[9] == 0 && b[10] == 0 && b[11] == 13 && !memcmp(b + 12, "IHDR", 4))
		{
			unsigned long w = ((unsigned long)b[16] << 24) | ((unsigned long)b[17] << 16) | (b[18] << 8) | b[19];
			unsigned long h = ((unsigned long)b[20] << 24) | ((unsigned long)b[21] << 16) | (b[22] << 8) | b[23];
			valid = w && h && w <= 512 && h <= 512;
		}
	}
	else if (fread(b, 1, 2, in) == 2 && b[0] == 255 && b[1] == 0xd8)
	{
		while (ftell(in) >= 0 && ftell(in) < 256 * 1024)
		{
			if (fgetc(in) != 255)
				break;
			int marker;
			do { marker = fgetc(in); } while (marker == 255);
			if (marker <= 0 || marker == 0xda || marker == 0xd9 || fread(b, 1, 2, in) != 2)
				break;
			int length = (b[0] << 8) | b[1];
			if (length < 2)
				break;
			if (marker == 0xc0 || marker == 0xc1 || marker == 0xc2)
			{
				if (length >= 8 && fread(b, 1, 6, in) == 6)
				{
					int h = (b[1] << 8) | b[2], w = (b[3] << 8) | b[4];
					valid = b[0] == 8 && (b[5] == 1 || b[5] == 3) && w > 0 && h > 0 && w <= 512 && h <= 512;
				}
				break;
			}
			if ((marker >= 0xc0 && marker <= 0xcf && marker != 0xc4 && marker != 0xc8 && marker != 0xcc)
				|| fseek(in, length - 2, SEEK_CUR))
				break;
		}
	}
	fclose(in);
	return valid;
}

ePtr<gPixmap> eListboxServiceContent::servicePicon(const eServiceReference &ref, const std::string &name)
{
	ePtr<gPixmap> pic;
	if (!m_picons_enabled || ref.flags & (eServiceReference::isDirectory | eServiceReference::isMarker))
		return pic;
	/* Capture actual painted rows, so alphabetic lists, Favorites and custom sorted lists all
	   request the right channels. Python drains these requests; paint itself never uses the network. */
	if ((ref.getUnsignedData(4) & 0xffff0000) == 0xfffe0000 && m_picon_requests.size() < 64)
		m_picon_requests.insert(ref.toString());
	std::string text = ref.toString(), base;
	const std::string key = text + '\0' + name;
	auto cached = m_picon_cache.find(key);
	if (cached != m_picon_cache.end())
	{
		cached->second.second = ++m_picon_clock;
		return cached->second.first;
	}
	auto load = [&pic](const std::string &file) {
		bool png = file.size() >= 4 && file.compare(file.size() - 4, 4, ".png") == 0;
		struct stat st;
		if (stat(file.c_str(), &st) || !S_ISREG(st.st_mode)
			|| st.st_size <= 0 || st.st_size > 256 * 1024)
			return;
		if (!hdsSmallPicon(file, png))
			return;
		if (png)
			loadPNG(pic, file.c_str());
		else
			loadJPG(pic, file.c_str());
		if (pic && (pic->size().width() > 512 || pic->size().height() > 512))
			pic = 0;
	};
	if (m_picon_resolver)
	{
		// Same search as on bars, only on visible rows out of cache.
		ePyObject args = PyTuple_New(2);
		ePyObject service = PyUnicode_DecodeUTF8(text.data(), text.size(), "surrogateescape");
		ePyObject channel = PyUnicode_DecodeUTF8(name.data(), name.size(), "surrogateescape");
		if (args && service && channel)
		{
			PyTuple_SET_ITEM(args, 0, service);
			PyTuple_SET_ITEM(args, 1, channel);
			ePyObject result = PyObject_CallObject(m_picon_resolver, args);
			if (result && PyUnicode_Check(result))
			{
				ePyObject path = PyUnicode_EncodeFSDefault(result);
				if (path)
				{
					load(std::string(PyBytes_AS_STRING(path), PyBytes_GET_SIZE(path)));
					Py_DECREF(path);
				}
			}
			Py_XDECREF(result);
		}
		else
		{
			Py_XDECREF(service);
			Py_XDECREF(channel);
		}
		Py_XDECREF(args);
		if (PyErr_Occurred())
			PyErr_Print();
	}
	else
	{
		std::vector<std::string> fields;
		size_t start = 0;
		for (int i = 0; i < 10; ++i)
		{
			size_t end = text.find(':', start);
			if (end == std::string::npos)
				return pic;
			fields.push_back(text.substr(start, end - start));
			start = end + 1;
		}
		auto makeName = [](const std::vector<std::string> &f) {
			std::string n;
			for (size_t i = 0; i < f.size(); ++i)
				n += (i ? "_" : "") + f[i];
			while (!n.empty() && n.back() == '_')
				n.pop_back();
			return n;
		};
		base = makeName(fields);
		std::vector<std::string> names(1, base);
		if (fields[2] != "1" && fields[2] != "0")
		{
			auto f = fields;
			f[2] = "1";
			names.push_back(makeName(f));
		}
		if (fields[0] == "4097" || fields[0] == "5001" || fields[0] == "5002" || fields[0] == "5003" || fields[0] == "8193" || fields[0] == "8739")
		{
			fields[0] = "1";
			names.push_back(makeName(fields));
			fields[2] = "1";
			names.push_back(makeName(fields));
		}
		for (const auto &name : names)
		{
			for (const auto &path : m_picon_paths)
			{
				for (const char *ext : {".png", ".jpg"})
				{
					std::string file = path + name + ext;
					load(file);
					if (pic)
						break;
				}
				if (pic)
					break;
			}
			if (pic)
				break;
		}
	}
	/* At most 64 decoded logos (64 MiB for maximum-size RGBA files), including misses.
	   Evict one least-recently-used entry; no full cache flush while scrolling. */
	if (m_picon_cache.size() >= 64)
	{
		auto oldest = std::min_element(m_picon_cache.begin(), m_picon_cache.end(),
			[](const auto &a, const auto &b) { return a.second.second < b.second.second; });
		m_picon_cache.erase(oldest);
	}
	m_picon_cache[key] = std::make_pair(pic, ++m_picon_clock);
	return pic;
}

void eListboxServiceContent::setPathLabel(const std::string &marker, const std::string &label)
{
	if (marker.empty())
		return;
	for (std::vector<std::pair<std::string, std::string> >::iterator i = m_path_labels.begin(); i != m_path_labels.end(); ++i)
	{
		if (i->first == marker)
		{
			i->second = label;
			return;
		}
	}
	m_path_labels.push_back(std::make_pair(marker, label));
}

void eListboxServiceContent::clearPathLabels()
{
	m_path_labels.clear();
}

void eListboxServiceContent::setServiceMarks(int marks, const std::string &crypted, const std::string &satellite,
	const std::string &cable, const std::string &terrestrial)
{
	if (marks == m_service_marks && crypted == m_mark_crypted && satellite == m_mark_satellite && cable == m_mark_cable
		&& terrestrial == m_mark_terrestrial)
		return;
	m_service_marks = marks;
	m_mark_crypted = crypted;
	m_mark_satellite = satellite;
	m_mark_cable = cable;
	m_mark_terrestrial = terrestrial;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setServiceTypeLabels(const std::string &sd, const std::string &hd, const std::string &uhd,
	const std::string &radio, const std::string &data)
{
	if (sd == m_type_sd && hd == m_type_hd && uhd == m_type_uhd && radio == m_type_radio && data == m_type_data)
		return;
	m_type_sd = sd;
	m_type_hd = hd;
	m_type_uhd = uhd;
	m_type_radio = radio;
	m_type_data = data;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setNameCentered(bool centered)
{
	if (m_name_centered == centered)
		return;
	m_name_centered = centered;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setProgressPercent(bool percent)
{
	if (percent == m_progress_percent)
		return;
	m_progress_percent = percent;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setPiconScale(int percent)
{
	percent = percent < 50 ? 50 : (percent > 200 ? 200 : percent);
	if (percent == m_picon_scale)
		return;
	m_picon_scale = percent;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setColumnWidth(int value)
{
	value = value > 0 ? value : 0;
	if (value == m_column_width)
		return;
	m_column_width = value;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setEventTitleColor(int rgb)
{
	if (m_event_title_color == rgb)
		return;
	m_event_title_color = rgb;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setInfoColumn(int x)
{
	x = x > 0 ? x : 0;
	if (x == m_info_column)
		return;
	m_info_column = x;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

/* the name of a conditional access system by its CAID (the usual first byte of each system); "" when not known */
static const char *hdsCaSystem(uint16_t caid)
{
	if ((caid & 0xFFF0) == 0x4AE0)
		return "DRE-Crypt";
	switch (caid >> 8)
	{
	case 0x01: return "Seca";
	case 0x05: return "Viaccess";
	case 0x06: return "Irdeto";
	case 0x09: return "Videoguard";
	case 0x0B: return "Conax";
	case 0x0D: return "Cryptoworks";
	case 0x0E: return "PowerVU";
	case 0x10: return "Tandberg";
	case 0x17: return "Betacrypt";
	case 0x18: return "Nagravision";
	case 0x26: return "BISS";
	case 0x56: return "Verimatrix";
	}
	return "";
}

/* Only a playable broadcast reference can carry DVB service and transport labels. */
static bool hdsDvbServiceRow(const eServiceReference &ref)
{
	return ref.type == eServiceReference::idDVB && ref.path.empty() &&
		!(ref.flags & (eServiceReference::isDirectory | eServiceReference::isMarker | eServiceReference::isGroup)) &&
		ref.getUnsignedData(1) > 0 && ref.getUnsignedData(1) <= 0xFFFF;
}

/* SD, HD, UHD, Radio or Data by the service type in the reference (EN 300 468), "" for the other types */
std::string eListboxServiceContent::serviceTypeLabel(const eServiceReference &ref) const
{
	if (!hdsDvbServiceRow(ref))
		return "";
	switch (ref.getData(0))
	{
	case 0x01: case 0x16: case 0x17: case 0x18:
		return m_type_sd;
	case 0x11: case 0x19: case 0x1A: case 0x1B:
		return m_type_hd;
	/* 0x1F signals HEVC, which can be HD or UHD. Without component descriptors its resolution is unknown. */
	case 0x20:
		return m_type_uhd;
	case 0x02: case 0x0A:
		return m_type_radio;
	case 0x0C: case 0x10:
		return m_type_data;
	}
	return "";
}

/* Small source symbols: own monochrome masks, no pixmap loading at paint time. */
static int hdsSourceIconSize(int height, int width)
{
	int size = std::min(24, std::min(height - 8, width / 3 - 6));
	return size >= 12 ? size : 0;
}

static void hdsDrawSourceIcon(gPainter &painter, int source, int x, int y, int size)
{
	static const unsigned short masks[3][16] = {
		{0, 0x0038, 0x0028, 0x0038, 0x0040, 0x1880, 0x0d00, 0x0600,
		 0x0700, 0x0f80, 0x1fc0, 0x3fe0, 0x0180, 0x0180, 0x07e0, 0},
		{0, 0, 0x03c0, 0x0420, 0x0810, 0x1008, 0x300c, 0x300c,
		 0x300c, 0x300c, 0x1008, 0x0810, 0x0420, 0x03c0, 0, 0},
		{0, 0x0180, 0x0180, 0x7ffe, 0x0180, 0x3ffc, 0x0180, 0x1ff8,
		 0x0180, 0x0180, 0x0180, 0x0180, 0x0180, 0x0180, 0x07e0, 0}
	};
	if (source < 1 || source > 3 || size < 12)
		return;
	for (int row = 0; row < 16; ++row)
		for (int col = 0; col < 16; )
		{
			if (!(masks[source - 1][row] & (1 << col))) { ++col; continue; }
			int begin = col++;
			while (col < 16 && (masks[source - 1][row] & (1 << col))) ++col;
			int left = begin * size / 16, top = row * size / 16;
			painter.fill(eRect(x + left, y + top, col * size / 16 - left,
				(row + 1) * size / 16 - top));
		}
}

/* the marks of a DVB service row (setServiceMarks), "" for anything else: read from the service database at paint
   time, so CAIDs learned at a zap show at once */
int eListboxServiceContent::serviceSource(const eServiceReference &ref)
{
	if (!hdsDvbServiceRow(ref))
	return 0;
	/* The channel database is already in memory. A namespace alone is not proof of a satellite transport;
	   ATSC also shares the cable/terrestrial namespaces. Do not retain a guess when the channel disappears. */
	int source = 0;
	eDVBDB *db = eDVBDB::getInstance();
	eDVBChannelID chid;
	((const eServiceReferenceDVB&)ref).getChannelID(chid);
	ePtr<iDVBFrontendParameters> parameters;
	int system = -1;
	if (db && !db->getChannelFrontendData(chid, parameters) && parameters && !parameters->getSystem(system))
	{
		switch (system)
		{
		case iDVBFrontend::feSatellite: source = 1; break;
		case iDVBFrontend::feCable: source = 2; break;
		case iDVBFrontend::feTerrestrial: source = 3; break;
		case iDVBFrontend::feATSC:
		{
			eDVBFrontendParametersATSC atsc;
			if (!parameters->getATSC(atsc))
			{
				if (atsc.system == eDVBFrontendParametersATSC::System_DVB_C_ANNEX_B)
					source = 2;
				else if (atsc.system == eDVBFrontendParametersATSC::System_ATSC)
					source = 3;
			}
			break;
		}
		}
	}
	return source;
}

std::string eListboxServiceContent::serviceMarks(const eServiceReference &ref) const
{
	if (!m_service_marks || !hdsDvbServiceRow(ref))
		return "";
	std::string marks;
	if (m_service_marks & markCrypted)
	{
		ePtr<eDVBService> service;
		eDVBDB *db = eDVBDB::getInstance();
		if (db && !db->getService((const eServiceReferenceDVB&)ref, service) && service &&
			(!service->m_ca.empty() || (service->m_flags & eDVBService::dxIsScrambledPMT)))
		{
			marks = m_mark_crypted;
			if (m_service_marks & markCaSystem)
			{
				/* at most two names, "+" when the service has more systems */
				std::string names;
				int count = 0;
				bool more = false;
				for (CAID_LIST::const_iterator i = service->m_ca.begin(); i != service->m_ca.end(); ++i)
				{
					std::string name = hdsCaSystem(*i);
					if (name.empty() || names.find(name) != std::string::npos)
						continue;
					if (count == 2)
					{
						more = true;
						break;
					}
					names += (count ? "/" : "") + name;
					++count;
				}
				if (!names.empty())
					marks = more ? names + "+" : names;
			}
		}
	}
	if (m_service_marks & markServiceType)
	{
		std::string type = serviceTypeLabel(ref);
		if (!type.empty())
			marks += (marks.empty() ? "" : "  ") + type;
	}
	if ((m_service_marks & markSource) && !(m_service_marks & markSourceIcon))
	{
		int kind = serviceSource(ref);
		std::string source = kind == 1 ? m_mark_satellite : kind == 2 ? m_mark_cable : kind == 3 ? m_mark_terrestrial : "";
		if (!source.empty())
			marks += (marks.empty() ? "" : "  ") + source;
	}
	return marks;
}

/* like the streamed services: the list is repainted when a label changes */
void eListboxServiceContent::setRefLabel(const eServiceReference &ref, const std::string &label)
{
	std::map<eServiceReference, std::string>::iterator i = m_ref_labels.find(ref);
	if (label.empty())
	{
		if (i == m_ref_labels.end())
			return;
		m_ref_labels.erase(i);
	}
	else if (i != m_ref_labels.end())
	{
		if (i->second == label)
			return;
		i->second = label;
	}
	else
		m_ref_labels[ref] = label;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

/* the operator's number of a service (the list of a cable network): drawn in the number column instead of the place */
void eListboxServiceContent::setRefNumber(const eServiceReference &ref, int number)
{
	std::map<eServiceReference, int>::iterator i = m_ref_numbers.find(ref);
	if (number <= 0)
	{
		if (i == m_ref_numbers.end())
			return;
		m_ref_numbers.erase(i);
	}
	else if (i != m_ref_numbers.end())
	{
		if (i->second == number)
			return;
		i->second = number;
	}
	else
		m_ref_numbers[ref] = number;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::clearRefNumbers()
{
	if (m_ref_numbers.empty())
		return;
	m_ref_numbers.clear();
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::clearRefLabels()
{
	if (m_ref_labels.empty())
		return;
	m_ref_labels.clear();
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

std::string eListboxServiceContent::pathLabel(const eServiceReference &ref) const
{
	if (m_path_labels.empty() || ref.path.empty())
		return std::string();
	for (std::vector<std::pair<std::string, std::string> >::const_iterator i = m_path_labels.begin(); i != m_path_labels.end(); ++i)
		if (ref.path.find(i->first) != std::string::npos)
			return i->second;
	return std::string();
}

void eListboxServiceContent::setProgressbarHeight(int height)
{
	m_progressbar_height = height > 0 ? height : 6;
}

void eListboxServiceContent::setProgressbarBorderWidth(int width)
{
	m_progressbar_border_width = width >= 0 ? width : 1;
}

void eListboxServiceContent::setColor(int color, gRGB &col)
{
	if ((color >= 0) && (color < colorElements))
	{
		m_color_set[color] = true;
		m_color[color] = col;
	}
}

void eListboxServiceContent::cursorHome()
{
	if (m_current_marked && m_saved_cursor == m_list.end())
	{
		if (m_cursor_number >= m_size)
		{
			m_cursor_number = m_size-1;
			--m_cursor;
		}
		while (m_cursor_number)
		{
			std::iter_swap(m_cursor--, m_cursor);
			--m_cursor_number;
			if (m_listbox && m_cursor_number)
				m_listbox->entryChanged(m_cursor_number);
		}
	}
	else
	{
		m_cursor = m_list.begin();
		m_cursor_number = 0;
	}
}

void eListboxServiceContent::cursorEnd()
{
	if (m_current_marked && m_saved_cursor == m_list.end())
	{
		while (m_cursor != m_list.end())
		{
			list::iterator prev = m_cursor++;
			++m_cursor_number;
			if ( prev != m_list.end() && m_cursor != m_list.end() )
			{
				std::iter_swap(m_cursor, prev);
				if ( m_listbox )
					m_listbox->entryChanged(m_cursor_number);
			}
		}
	}
	else
	{
		m_cursor = m_list.end();
		m_cursor_number = m_size;
	}
}

int eListboxServiceContent::setCurrentMarked(bool state)
{
	bool prev = m_current_marked;
	m_current_marked = state;

	if (state != prev && m_listbox)
	{
		m_listbox->entryChanged(m_cursor_number);
		if (!state)
		{
			if (!m_lst)
				m_service_center->list(m_root, m_lst);
			if (m_lst)
			{
				ePtr<iMutableServiceList> list;
				if (m_lst->startEdit(list))
					eDebug("no editable list");
				else
				{
					eServiceReference ref;
					getCurrent(ref);
					if(!ref)
						eDebug("no valid service selected");
					else
					{
						int pos = cursorGet();
						eDebugNoNewLine("move %s to %d ", ref.toString().c_str(), pos);
						if (list->moveService(ref, cursorGet()))
							eDebug("failed");
						else
							eDebug("ok");
					}
				}
			}
			else
				eDebug("no list available!");
		}
	}

	return 0;
}

int eListboxServiceContent::cursorMove(int count)
{
	int prev = m_cursor_number, last = m_cursor_number + count;
	if (count > 0)
	{
		while(count && m_cursor != m_list.end())
		{
			list::iterator prev_it = m_cursor++;
			if ( m_current_marked && m_cursor != m_list.end() && m_saved_cursor == m_list.end() )
			{
				std::iter_swap(prev_it, m_cursor);
				if ( m_listbox && prev != m_cursor_number && last != m_cursor_number )
					m_listbox->entryChanged(m_cursor_number);
			}
			++m_cursor_number;
			--count;
	}
	} else if (count < 0)
	{
		while (count && m_cursor != m_list.begin())
		{
			list::iterator prev_it = m_cursor--;
			if ( m_current_marked && m_cursor != m_list.end() && prev_it != m_list.end() && m_saved_cursor == m_list.end() )
			{
				std::iter_swap(prev_it, m_cursor);
				if ( m_listbox && prev != m_cursor_number && last != m_cursor_number )
					m_listbox->entryChanged(m_cursor_number);
			}
			--m_cursor_number;
			++count;
		}
	}
	return 0;
}

int eListboxServiceContent::cursorValid()
{
	return m_cursor != m_list.end();
}

int eListboxServiceContent::cursorSet(int n)
{
	cursorHome();
	cursorMove(n);
	return 0;
}

int eListboxServiceContent::cursorGet()
{
	return m_cursor_number;
}

void eListboxServiceContent::cursorSave()
{
	m_saved_cursor = m_cursor;
	m_saved_cursor_number = m_cursor_number;
}

void eListboxServiceContent::cursorRestore()
{
	m_cursor = m_saved_cursor;
	m_cursor_number = m_saved_cursor_number;
	m_saved_cursor = m_list.end();
}

int eListboxServiceContent::size()
{
	return m_size;
}
	
void eListboxServiceContent::setSize(const eSize &size)
{
	m_itemsize = size;
	if (m_visual_mode == visModeSimple)
		setVisualMode(m_visual_mode);
}

void eListboxServiceContent::paint(gPainter &painter, eWindowStyle &style, const ePoint &offset, int selected)
{
	painter.clip(eRect(offset, m_itemsize));
	eRect service_name_area = m_element_position[celServiceName];
	eRect event_progress_area = m_element_position[celServiceEventProgressbar];
	if (event_progress_area.width() > 0 && event_progress_area.left() > service_name_area.left())
	{
		// Scrollbar can shrink the drawn space relative to the widget width.
		int right = std::min(m_itemsize.width(), event_progress_area.right());
		int width = std::min(event_progress_area.width(), std::max(0, right - service_name_area.left() - 10));
		event_progress_area = eRect(right - width, event_progress_area.top(), width, event_progress_area.height());
		service_name_area.setWidth(std::max(0, event_progress_area.left() - 10 - service_name_area.left()));
	}

	int marked = 0;

	if (m_current_marked && selected)
		marked = 2;
	else if (cursorValid() && isMarked(*m_cursor))
	{
		if (selected)
			marked = 2;
		else
			marked = 1;
	}
	else
		style.setStyle(painter, selected ? eWindowStyle::styleListboxSelected : eWindowStyle::styleListboxNormal);

	/* HDSatelit 0.7.4: the row of the skin's serviceList template, when one is chosen (setTemplateBuildFunc) */
	if (m_template_build && m_template_row && cursorValid() && paintTemplateRow(painter, style, offset, selected, marked))
	{
		painter.clippop();
		return;
	}

	eListboxStyle *local_style = 0;

		/* get local listbox style, if present */
	if (m_listbox)
		local_style = m_listbox->getLocalStyle();

	if (marked == 1)  // marked
	{
		style.setStyle(painter, eWindowStyle::styleListboxMarked);
		if (m_color_set[markedForeground])
			painter.setForegroundColor(m_color[markedForeground]);
		if (m_color_set[markedBackground])
			painter.setBackgroundColor(m_color[markedBackground]);
	}
	else if (marked == 2) // marked and selected
	{
		style.setStyle(painter, eWindowStyle::styleListboxMarkedAndSelected);
		if (m_color_set[markedForegroundSelected])
			painter.setForegroundColor(m_color[markedForegroundSelected]);
		if (m_color_set[markedBackgroundSelected])
			painter.setBackgroundColor(m_color[markedBackgroundSelected]);
	}
	else if (local_style)
	{
		if (selected)
		{
			/* if we have a local background color set, use that. */
			if (local_style->m_background_color_selected_set)
				painter.setBackgroundColor(local_style->m_background_color_selected);
			/* same for foreground */
			if (local_style->m_foreground_color_selected_set)
				painter.setForegroundColor(local_style->m_foreground_color_selected);
		}
		else
		{
			/* if we have a local background color set, use that. */
			if (local_style->m_background_color_set)
				painter.setBackgroundColor(local_style->m_background_color);
			/* same for foreground */
			if (local_style->m_foreground_color_set)
				painter.setForegroundColor(local_style->m_foreground_color);
		}
	}

	/* HDSatelit 0.7.4: the row with rounded corners or a gradient (skins written for other images; not for the marked
	   rows, which keep their own colours); otherwise as before */
	if (!marked && m_listbox && m_listbox->paintItemBackground(painter, style, eRect(offset, m_itemsize), selected))
		;
	else if (!local_style || !local_style->m_transparent_background)
		/* if we have no transparent background */
	{
		/* blit background picture, if available (otherwise, clear only) */
		if (local_style && local_style->m_background)
			painter.blit(local_style->m_background, offset, eRect(), 0);
		else
			painter.clear();
	} else
	{
		if (local_style->m_background)
			painter.blit(local_style->m_background, offset, eRect(), gPainter::BT_ALPHATEST);
		else if (selected && !local_style->m_selection)
			painter.clear();
	}

	if (cursorValid())
	{
			/* get service information */
		ePtr<iStaticServiceInformation> service_info;
		m_service_center->info(*m_cursor, service_info);
		std::string service_name;
		if (service_info)
			service_info->getName(*m_cursor, service_name);
		eServiceReference ref = *m_cursor;
		bool isMarker = ref.flags & eServiceReference::isMarker;
		bool isPlayable = !(ref.flags & eServiceReference::isDirectory || isMarker);
		bool paintProgress = false;
		ePtr<eServiceEvent> evt;

		bool serviceAvail = true;
		bool notPlayable = false;

		if (!marked && isPlayable && service_info && (m_is_playable_ignore.valid() || m_fallback_enabled))
		{
			/* the question is whether the live service could switch to this service: network streams that stop for it
			   do not keep the service grey (lib/dvb/hdscedare.h) */
			eDVBZapQuery zap_query;
			notPlayable = !service_info->isPlayable(*m_cursor, m_is_playable_ignore);
		}
		if (notPlayable)
		{
			int fallback_color = selected ? serviceSelectedFallback : serviceItemFallback;
			if (m_fallback_enabled && ref.type == eServiceReference::idDVB && ref.path.empty() && m_color_set[fallback_color])
				painter.setForegroundColor(m_color[fallback_color]);
			else if (m_color_set[serviceNotAvail])
				painter.setForegroundColor(m_color[serviceNotAvail]);
			else
				painter.setForegroundColor(gRGB(0xbbbbbb));
			serviceAvail = false;
		}
		/* a service being recorded now: number and name in the recording color; the selected row keeps its colors,
		   readable on the selection */
		else if (!marked && !selected && isPlayable && m_color_set[serviceRecorded] && isRecorded(ref))
			painter.setForegroundColor(m_color[serviceRecorded]);

		if (selected && local_style && local_style->m_selection)
			painter.blit(local_style->m_selection, offset, eRect(), gPainter::BT_ALPHATEST);

		/* a service streamed to the network now (addStreamed): its mark at the right end of the row, the pixmap
		   picStreamed and the text of setStreamedLabel; the path label (if any) moves to its left */
		ePtr<eTextPara> mark_para;
		int mark_width = 0, mark_right = 0, mark_pixmap_width = 0;
		if (isPlayable && m_visual_mode == visModeComplex && isStreamed(ref))
		{
			const eRect &row = service_name_area;
			mark_right = row.left() + row.width();
			if (m_itemsize.width() > 0 && m_itemsize.width() < mark_right)
				mark_right = m_itemsize.width();
			if (m_pixmaps[picStreamed])
				mark_pixmap_width = m_pixmaps[picStreamed]->size().width();
			int text_width = 0;
			if (!m_streamed_label.empty() && m_element_font[celServiceInfo])
			{
				mark_para = new eTextPara(eRect(0, 0, m_itemsize.width(), m_itemsize.height()));
				mark_para->setFont(m_element_font[celServiceInfo]);
				mark_para->renderString(m_streamed_label.c_str());
				text_width = mark_para->getBoundBox().width();
			}
			if (mark_pixmap_width || text_width)
				mark_width = mark_pixmap_width + (mark_pixmap_width && text_width ? 6 : 0) + text_width + 16;
		}

		/* label of a service by its path (setPathLabel): kept free at the right end of the row; the row ends where the
		   item ends (m_itemsize: without the scrollbar), even if the name area is wider */
		std::string label;
		int label_width = 0, label_right = 0, source_icon = 0, source_size = 0;
		if (isPlayable && m_visual_mode == visModeComplex && m_element_font[celServiceInfo])
		{
			std::map<eServiceReference, std::string>::const_iterator rl = m_ref_labels.find(ref);
			label = rl != m_ref_labels.end() ? rl->second : pathLabel(ref);
			if (label.empty())
			{
				label = serviceMarks(ref);
				if ((m_service_marks & (markSource | markSourceIcon)) == (markSource | markSourceIcon))
				{
					source_icon = serviceSource(ref);
					if (source_icon)
						source_size = hdsSourceIconSize(m_itemsize.height(), std::min(m_itemsize.width(), service_name_area.right()) - service_name_area.left() - mark_width);
				}
			}
			if (!label.empty() || source_size)
			{
				ePtr<eTextPara> measure = new eTextPara(eRect(0, 0, m_itemsize.width(), m_itemsize.height()));
				measure->setFont(m_element_font[celServiceInfo]);
				measure->renderString(label.c_str());
				label_width = (label.empty() ? 0 : measure->getBoundBox().width()) + 16 + (source_size ? source_size + 6 : 0);
				const eRect &row = service_name_area;
				label_right = row.left() + row.width();
				if (m_itemsize.width() > 0 && m_itemsize.width() < label_right)
					label_right = m_itemsize.width();
				label_right -= mark_width;
				if (m_service_marks & markSourceIcon)
				{
					int available = std::max(0, label_right - service_name_area.left());
					label_width = std::min(label_width, std::min(available, std::max(available / 2, source_size + 22)));
				}
			}
		}
		/* where the labels at the right end of the row begin (0: none) */
		int labels_left = label_width ? label_right - label_width : (mark_width ? mark_right - mark_width : 0);

		int xoffset=0;  // used as offset when painting the folder/marker symbol or the serviceevent progress
		ePtr<gPixmap> service_picon;
		if (isPlayable && m_visual_mode == visModeComplex)
			service_picon = servicePicon(ref, service_name);

		for (int e = 0; e < celElements; ++e)
		{
			if (m_element_font[e])
			{
				int flags=gPainter::RT_VALIGN_CENTER,
					yoffs = 0,
					xoffs = xoffset;
				eRect area = e == celServiceName ? service_name_area : m_element_position[e];
				if (!isPlayable && e == celServiceName && m_nonplayable_margin)
				{
					int margin = std::min(m_nonplayable_margin, std::max(0, area.width() / 2));
					area.moveBy(ePoint(margin, 0));
					area.setWidth(std::max(0, area.width() - 2 * margin));
				}
				std::string text = "<n/a>";
				int reserved = 0;  // width kept free at the right for the label
				xoffset=0;

				switch (e)
				{
				case celServiceNumber:
				{
					/* a numbered marker (shown only while the list is edited) has its number, as in OE-Alliance; the operator's
					   numbers (setRefNumber) or the place in the list (numberText, the same for the template rows) */
					text = numberText();
					if (text.empty())
						continue;
					flags|=gPainter::RT_HALIGN_RIGHT;
					break;
				}
				case celServiceName:
				{
					if (service_picon && area.height() > 4)
					{
						/* HDSatelit 0.7.5 (LCS): the size of the picons (setPiconScale); smaller ones also get a smaller
						   place, bigger ones may be wider and take the whole height of the row */
						int slot = std::min(96 * m_picon_scale / 100, area.height() * 2 * m_picon_scale / 100);
						int h = m_picon_scale > 100 ? area.height() : (area.height() - 4) * m_picon_scale / 100;
						if (h < 1)
							h = 1;
						int w = std::max(1, service_picon->size().width() * h / std::max(1, service_picon->size().height()));
						if (w > slot)
						{
							h = std::max(1, h * slot / w);
							w = slot;
						}
						eRect where(area.left() + xoffs + (slot - w) / 2, area.top() + (area.height() - h) / 2, w, h);
						where.moveBy(offset);
						painter.blitScale(service_picon, where, eRect(), gPainter::BT_ALPHABLEND);
						xoffs += slot + 8;
					}
					text = service_name;
					if (labels_left)
						reserved = std::max(0, area.left() + area.width() - labels_left);
					break;
				}
				case celServiceInfo:
				{
					bool has_event = isPlayable && service_info && !service_info->getEvent(*m_cursor, evt) && !evt->getEventName().empty();
					if (!has_event && label.empty() && !source_size)
						continue;
					if (serviceAvail)
					{
						if (!selected && m_color_set[serviceDescriptionColor])
							painter.setForegroundColor(m_color[serviceDescriptionColor]);
						else if (selected && m_color_set[serviceDescriptionColorSelected])
							painter.setForegroundColor(m_color[serviceDescriptionColorSelected]);
					}
					else if (m_fallback_enabled && ref.type == eServiceReference::idDVB && ref.path.empty())
					{
						int color = selected ? serviceDescriptionColorSelectedFallback : serviceDescriptionColorFallback;
						if (m_color_set[color])
							painter.setForegroundColor(m_color[color]);
					}
					if (source_size)
					{
						painter.clip(eRect(offset.x(), offset.y(), m_itemsize.width(), m_itemsize.height()));
						hdsDrawSourceIcon(painter, source_icon, offset.x() + label_right - source_size,
							offset.y() + (m_itemsize.height() - source_size) / 2, source_size);
						painter.clippop();
					}
					if (!label.empty())
					{
						/* right end of the row, vertically centered */
						eRect where(label_right - label_width + 16, area.top(), std::max(0, label_width - 16 - (source_size ? source_size + 6 : 0)), area.height());
						ePtr<eTextPara> lpara = new eTextPara(where);
						lpara->setFont(m_element_font[e]);
						lpara->renderString(label.c_str());
						lpara->realign(eTextPara::dirRight);
						eRect lbox = lpara->getBoundBox();
						if (m_service_marks & markSourceIcon)
							painter.clip(eRect(offset.x() + where.left(), offset.y() + where.top(), where.width(), where.height()));
						painter.renderPara(lpara, offset + ePoint(0, (area.height() - lbox.height()) / 2 - lbox.top()));
						if (m_service_marks & markSourceIcon)
							painter.clippop();
						if (!has_event)
							continue;
					}
					if (labels_left)
						reserved = std::max(0, area.left() + area.width() - labels_left);
					if (!has_event)
						continue;
					text = evt->getEventName();
					break;
				}
				}

				eRect tmp = area;
				tmp.setWidth(tmp.width()-xoffs-reserved);
				/* HDSatelit 0.7.5 (LCS): with the event column (setInfoColumn) the name ends before the column */
				if (isPlayable && e == celServiceName && m_info_column > area.left() + xoffs + m_items_distance)
					tmp.setWidth(std::min(tmp.width(), m_info_column - m_items_distance - area.left() - xoffs));
				/* HDSatelit 0.8.0 (API1): setColumnWidth, from the themes written for other images: the width of the name column
				   after the number and the picon (setInfoColumn, when set, stays first) */
				else if (isPlayable && e == celServiceName && m_info_column <= 0 && m_column_width > m_items_distance)
					tmp.setWidth(std::min(tmp.width(), m_column_width - m_items_distance));
				if (tmp.width() <= 0)
					continue;

				// Translate only the visible event column. Keep the original on any callback failure.
				if (e == celServiceInfo && m_event_title_func)
				{
					PyObject *result = PyObject_CallFunction(m_event_title_func, "s", text.c_str());
					if (result && PyUnicode_Check(result))
					{
						const char *title = PyUnicode_AsUTF8(result);
						if (title && *title)
							text = title;
					}
					Py_XDECREF(result);
					if (PyErr_Occurred())
						PyErr_Clear();
				}

				eTextPara *para = new eTextPara(tmp);
				para->setFont(m_element_font[e]);
				para->renderString(text.c_str());
				if (e == celServiceInfo && m_event_title_color >= 0)
					para->setInitialColor(m_event_title_color);

				if (isPlayable && e == celServiceName)
				{
					eRect bbox = para->getBoundBox();
					int name_width = bbox.width() + m_items_distance;
					if (m_info_column > area.left() + xoffs + m_items_distance && m_info_column < area.left() + area.width())
						name_width = m_info_column - area.left() - xoffs;
					else if (m_info_column <= 0 && m_column_width > m_items_distance && xoffs + m_column_width < area.width())
						name_width = m_column_width;
					m_element_position[celServiceInfo].setLeft(area.left()+name_width+xoffs);
					m_element_position[celServiceInfo].setTop(area.top());
					m_element_position[celServiceInfo].setWidth(area.width()-(name_width+xoffs));
					m_element_position[celServiceInfo].setHeight(area.height());
				}

					/* HDSatelit: a name or an event wider than its place is drawn from its beginning, cut cleanly at
					   the edge of the place, and scrolls on the selected row (eDerulare, lib/gui/elabel.h) */
				int overflow = para->getBoundBox().right() - tmp.right();
				if (overflow <= 1)
				{
					overflow = 0;
					if (e == celServiceName && m_name_centered)
						para->realign(eTextPara::dirCenter);
					else if (flags & gPainter::RT_HALIGN_RIGHT)
						para->realign(eTextPara::dirRight);
					else if (flags & gPainter::RT_HALIGN_CENTER)
						para->realign(eTextPara::dirCenter);
					else if (flags & gPainter::RT_HALIGN_BLOCK)
						para->realign(eTextPara::dirBlock);
				}

				if (flags & gPainter::RT_VALIGN_CENTER)
				{
					eRect bbox = para->getBoundBox();
					int vcentered_top = (area.height() - bbox.height()) / 2;
					yoffs = vcentered_top - bbox.top();
				}

				if (overflow)
				{
					int dx = (selected && m_listbox) ? m_listbox->selectedRowScroller()->shift(overflow) : 0;
					painter.clip(eRect(offset.x() + xoffs + tmp.left(), offset.y() + tmp.top(), tmp.width(), tmp.height()));
					painter.renderPara(para, offset + ePoint(xoffs - dx, yoffs));
					painter.clippop();
				}
				else
					painter.renderPara(para, offset+ePoint(xoffs, yoffs));
			}
			else if (e == celServiceTypePixmap || e == celFolderPixmap || e == celMarkerPixmap)
			{
				if (e == celServiceTypePixmap && (m_service_marks & markSourceIcon) && !(ref.flags & eServiceReference::isGroup))
					continue;
				int orbpos = m_cursor->getUnsignedData(4) >> 16;
				ePtr<gPixmap> &pixmap =
					(e == celFolderPixmap) ? m_pixmaps[picFolder] :
					(e == celMarkerPixmap) ? m_pixmaps[picMarker] :
					(m_cursor->flags & eServiceReference::isGroup) ? m_pixmaps[picServiceGroup] :
					(orbpos == 0xFFFF) ? m_pixmaps[picDVB_C] :
					(orbpos == 0xEEEE) ? m_pixmaps[picDVB_T] : m_pixmaps[picDVB_S];
				if (pixmap)
				{
					eSize pixmap_size = pixmap->size();
					int p = celServiceInfo;
					if (e == celFolderPixmap)
						p = celServiceName;
					else if (e == celMarkerPixmap)
						p = celServiceNumber;
					eRect area = m_element_position[p];
					int correction = (area.height() - pixmap_size.height()) / 2;

					if (isPlayable)
					{
						if (e != celServiceTypePixmap)
							continue;
						m_element_position[celServiceInfo] = area;
						m_element_position[celServiceInfo].setLeft(area.left() + pixmap_size.width() + 8);
						m_element_position[celServiceInfo].setWidth(area.width() - pixmap_size.width() - 8);
					}
					else if (m_cursor->flags & eServiceReference::isDirectory)
					{
						if (e != celFolderPixmap)
							continue;
						xoffset = pixmap_size.width() + 8;
					}
					else if (m_cursor->flags & eServiceReference::isMarker)
					{
						if (e != celMarkerPixmap)
							continue;
					}
					else
						eFatal("unknown service type in listboxservice");

					area.moveBy(offset);
					painter.clip(area);
					painter.blit(pixmap, offset+ePoint(area.left(), correction), area, gPainter::BT_ALPHATEST);
					painter.clippop();
				}
			}
			else if (e == celServiceEventProgressbar)
			{
				eRect area = event_progress_area;
				if (area.width() > 0 && (isPlayable || isMarker))
				{
					// we schedule it to paint it as last element.. so we dont need to reset fore/background color
					paintProgress = isPlayable;
					// Right bar already has space separate from text.
					if (area.left() <= service_name_area.left())
						xoffset = area.width() + 10;
				}
			}
		}
		if (mark_width)
		{
			int x = mark_right - mark_width + 16;
			if (mark_pixmap_width)
			{
				ePtr<gPixmap> &pixmap = m_pixmaps[picStreamed];
				painter.blit(pixmap, offset + ePoint(x, (m_itemsize.height() - pixmap->size().height()) / 2), eRect(), gPainter::BT_ALPHABLEND);
				x += mark_pixmap_width + 6;
			}
			if (mark_para)
			{
				int color = selected ? serviceStreamedSelected : serviceStreamed;
				if (m_color_set[color])
					painter.setForegroundColor(m_color[color]);
				eRect box = mark_para->getBoundBox();
				painter.renderPara(mark_para, offset + ePoint(x - box.left(), (m_itemsize.height() - box.height()) / 2 - box.top()));
			}
		}
		if (selected && (!local_style || !local_style->m_selection))
			style.drawFrame(painter, eRect(offset, m_itemsize), eWindowStyle::frameListboxEntry);
		if (paintProgress && evt && m_progress_percent && m_element_font[celServiceInfo])
		{
			/* HDSatelit 0.7.5 (LCS): the percent of the event, in the color of the bar, in the place of the bar */
			eRect area = event_progress_area;
			time_t now = time(0);
			int duration = evt->getDuration();
			int percent = duration > 0 ? (int)(100 * (now - evt->getBeginTime()) / duration) : 0;
			percent = percent < 0 ? 0 : (percent > 100 ? 100 : percent);
			std::string text = std::to_string(percent) + "%";
			if (!selected && m_color_set[serviceEventProgressbarColor])
				painter.setForegroundColor(m_color[serviceEventProgressbarColor]);
			else if (selected && m_color_set[serviceEventProgressbarColorSelected])
				painter.setForegroundColor(m_color[serviceEventProgressbarColorSelected]);
			ePtr<eTextPara> ppara = new eTextPara(eRect(area.left(), 0, area.width(), m_itemsize.height()));
			ppara->setFont(m_element_font[celServiceInfo]);
			ppara->renderString(text.c_str());
			ppara->realign(eTextPara::dirRight);
			eRect pbox = ppara->getBoundBox();
			painter.renderPara(ppara, offset + ePoint(0, (m_itemsize.height() - pbox.height()) / 2 - pbox.top()));
		}
		else if (paintProgress && evt)
		{
			eRect area = event_progress_area;
			if (!selected && m_color_set[serviceEventProgressbarBorderColor])
				painter.setForegroundColor(m_color[serviceEventProgressbarBorderColor]);
			else if (selected && m_color_set[serviceEventProgressbarBorderColorSelected])
				painter.setForegroundColor(m_color[serviceEventProgressbarBorderColorSelected]);

			int border = m_progressbar_border_width;
			int progressH = m_progressbar_height;
			int progressX = area.left() + offset.x();
			int progressW = area.width() - 2 * border;
			int progressT = offset.y() + (m_itemsize.height() - progressH - 2*border) / 2;

			// paint progressbar frame
			painter.fill(eRect(progressX, progressT, area.width(), border));
			painter.fill(eRect(progressX, progressT + border, border, progressH));
			painter.fill(eRect(progressX, progressT + progressH + border, area.width(), border));
			painter.fill(eRect(progressX + area.width() - border, progressT + border, border, progressH));

			// calculate value
			time_t now = time(0);
			/* an event without duration must not divide by zero; the value stays inside the bar */
			int duration = evt->getDuration();
			int value = duration > 0 ? (int)(progressW * (now - evt->getBeginTime()) / duration) : 0;
			if (value < 0)
				value = 0;
			else if (value > progressW)
				value = progressW;

			eRect tmp = eRect(progressX + border, progressT + border, value, progressH);
			ePtr<gPixmap> &pixmap = m_pixmaps[picServiceEventProgressbar];
			if (pixmap)
			{
				area.moveBy(offset);
				painter.clip(area);
				painter.blit(pixmap, ePoint(progressX + border, progressT + border), tmp, gPainter::BT_ALPHATEST);
				painter.clippop();
			}
			else
			{
				if (!selected && m_color_set[serviceEventProgressbarColor])
					painter.setForegroundColor(m_color[serviceEventProgressbarColor]);
				else if (selected && m_color_set[serviceEventProgressbarColorSelected])
					painter.setForegroundColor(m_color[serviceEventProgressbarColorSelected]);
				painter.fill(tmp);
			}
		}
	}
	painter.clippop();
}

void eListboxServiceContent::setIgnoreService( const eServiceReference &service )
{
	m_is_playable_ignore=service;
	if (m_listbox && m_listbox->isVisible())
		m_listbox->invalidate();
}

void eListboxServiceContent::setItemHeight(int height)
{
	if (m_itemheight == height)
		return;
	m_itemheight = height;
	if (m_listbox)
		m_listbox->setItemHeight(height);
}

void eListboxServiceContent::setItemsDistances(int distance)
{
	distance = std::max(0, std::min(100, distance));
	if (distance == m_items_distance)
		return;
	m_items_distance = distance;
	if (m_listbox)
		m_listbox->invalidate();
}

void eListboxServiceContent::setNonplayableMargins(int margin)
{
	m_nonplayable_margin = std::max(0, margin);
	if (m_listbox)
		m_listbox->invalidate();
}

void eListboxServiceContent::setFallbackEnabled(bool enabled)
{
	if (m_fallback_enabled == enabled)
		return;
	m_fallback_enabled = enabled;
	if (m_listbox)
		m_listbox->invalidate();
}
