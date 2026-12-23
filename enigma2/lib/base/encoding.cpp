#include <cctype>
#include <cstdlib>
#include <fstream>
#include <sstream>
#include <lib/base/encoding.h>
#include <lib/base/eerror.h>
#include <lib/base/eenv.h>

eDVBTextEncodingHandler encodingHandler;  // the one and only instance

namespace
{
bool parseNumber(const std::string &word, unsigned &number)
{
	if (word.empty() || !std::isdigit(static_cast<unsigned char>(word[0])))
		return false;
	char *end;
	const int base = word.size() > 2 && word[0] == '0' && (word[1] == 'x' || word[1] == 'X') ? 16 : 10;
	unsigned long value = std::strtoul(word.c_str(), &end, base);
	if (end != word.c_str() + word.size() || value > 0xffff)
		return false;
	number = value;
	return true;
}

void uppercase(std::string &word)
{
	for (char &c : word)
		c = std::toupper(static_cast<unsigned char>(c));
}

bool parseTable(std::string name, int &table)
{
	uppercase(name);
	int flags = 0;
	if (name.compare(0, 2, "N:") == 0 || name.compare(0, 5, "NOID:") == 0)
	{
		flags = eDVBTextEncodingHandler::NO_ENCODING_ID;
		name.erase(0, name.find(':') + 1);
	}

	unsigned iso;
	if (name == "UTF8" || name == "UTF-8")
		table = eDVBTextEncodingHandler::UTF8_ENCODING;
	else if (name == "ISO6937" || name == "ISO6397")
		table = 0;
	else if (name.compare(0, 8, "ISO8859-") == 0 && parseNumber(name.substr(8), iso) && iso >= 1 && iso <= 16 && iso != 12)
		table = iso;
	else
		return false;
	table |= flags;
	return true;
}
}

eDVBTextEncodingHandler::eDVBTextEncodingHandler()
{
	std::string file = eEnv::resolve("${datadir}/enigma2/encoding.conf");
	std::ifstream input(file);
	if (!input)
		eDebug("[eDVBTextEncodingHandler] couldn't open %s !", file.c_str());

	std::string line;
	while (std::getline(input, line))
	{
		std::istringstream fields(line.substr(0, line.find('#')));
		std::string first, second, name, extra;
		if (!(fields >> first >> second))
			continue;
		unsigned tsid, onid;
		int table;
		if (parseNumber(first, tsid) && parseNumber(second, onid))
		{
			const int key = (tsid << 16) | onid;
			// Only a bare pair enables the legacy combining accents.
			if (!(fields >> name))
				m_TransponderUseTwoCharMapping.insert(key);
			else if (!(fields >> extra) && parseTable(name, table))
				m_TransponderDefaultMapping[key] = table;
			else
				eDebug("couldn't parse %s", line.c_str());
		}
		else if (std::isalpha(static_cast<unsigned char>(first[0])) && !(fields >> extra) && parseTable(second, table))
		{
			for (char &c : first)
				c = std::tolower(static_cast<unsigned char>(c));
			m_CountryCodeDefaultMapping[first] = table;
			uppercase(first);
			m_CountryCodeDefaultMapping[first] = table;
		}
		else
			eDebug("couldn't parse %s", line.c_str());
	}
}

void eDVBTextEncodingHandler::getTransponderDefaultMapping(int tsidonid, int &table)
{
	std::map<int, int>::iterator it =
		m_TransponderDefaultMapping.find(tsidonid);
	if ( it != m_TransponderDefaultMapping.end() )
		table = it->second;
}

bool eDVBTextEncodingHandler::getTransponderUseTwoCharMapping(int tsidonid)
{
	return m_TransponderUseTwoCharMapping.find(tsidonid) != m_TransponderUseTwoCharMapping.end();
}

int eDVBTextEncodingHandler::getCountryCodeDefaultMapping( const std::string &country_code )
{
	std::map<std::string, int>::iterator it =
		m_CountryCodeDefaultMapping.find(country_code);
	if ( it != m_CountryCodeDefaultMapping.end() )
		return it->second;
	return 1;  // ISO8859-1 / Latin1
}
