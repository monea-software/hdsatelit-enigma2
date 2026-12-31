# hds-paul: only the parts of RHVoice that a voice needs (core, its HTS engine, the C interface) and our small program.
# SRC = the src folder of RHVoice; HERE = the folder of hds-paul.c and of the small boost header; mini also
# holds the two config.h that CMake writes
VPATH = $(SRC)/core $(SRC)/hts_engine $(SRC)/lib $(HERE)
INC = -I$(HERE)/mini -I$(SRC)/include -I$(SRC)/third-party/utf8 -I$(SRC)/third-party/rapidxml -I$(SRC)/hts_engine
DEF = -DNDEBUG
OBJ = $(patsubst %.cpp,%.o,$(filter-out emoji_data.cpp unidata.cpp,$(notdir $(wildcard $(SRC)/core/*.cpp)))) lib.o hds-paul.o \
	$(patsubst %.c,%.o,$(notdir $(wildcard $(SRC)/hts_engine/*.c)))

hds-paul: $(OBJ)
	$(CXX) $(CXXFLAGS) $(LDFLAGS) $^ -o $@ -lm

%.o: %.cpp
	$(CXX) $(CXXFLAGS) -std=gnu++20 $(DEF) $(INC) -c $< -o $@

%.o: %.c
	$(CC) $(CFLAGS) $(DEF) $(INC) -c $< -o $@
