# Copyright (C) 2026 moneasoftware.com (Monea Eduard) & hdsatelit.com (HD Satelit)
# SPDX-License-Identifier: GPL-3.0-or-later
#
# hds-dab-sdr: tinta proprie peste nucleul welle.io, fara interfata, fara decodare de sunet si fara recodare.
# Lipsesc intentionat: faad2, mpg123, lame, alsa. Sunetul iese comprimat (LOAS la DAB+, cadre MP2 la DAB), iar decodarea
# o face placa receptorului. Fisierele welle.io/DABlin raman ale autorilor lor; lista de mai jos e tot ce intra in program.
cmake_minimum_required(VERSION 3.5)
project(hds-dab-sdr LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 14)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
	set(CMAKE_BUILD_TYPE "Release")
endif()

option(HDS_RTLSDR "stick USB prin librtlsdr" ON)
option(HDS_KISSFFT "KISS FFT in loc de FFTW (probele de pe PC)" OFF)

set(W ${CMAKE_CURRENT_SOURCE_DIR}/..)
list(INSERT CMAKE_MODULE_PATH 0 ${W}/cmake/Modules)

find_package(Threads REQUIRED)
add_definitions(-DDABLIN_AAC_NONE -DHDS_SUNET_COMPRIMAT -DCURRENT_VERSION="hds-dab-sdr")

set(surse
	main.cpp
	${W}/src/backend/dab-audio.cpp
	${W}/src/backend/decoder_adapter.cpp
	${W}/src/backend/dabplus_decoder.cpp
	${W}/src/backend/charsets.cpp
	${W}/src/backend/dab-constants.cpp
	${W}/src/backend/mot_manager.cpp
	${W}/src/backend/pad_decoder.cpp
	${W}/src/backend/eep-protection.cpp
	${W}/src/backend/fib-processor.cpp
	${W}/src/backend/fic-handler.cpp
	${W}/src/backend/msc-handler.cpp
	${W}/src/backend/freq-interleaver.cpp
	${W}/src/backend/ofdm-decoder.cpp
	${W}/src/backend/ofdm-processor.cpp
	${W}/src/backend/phasereference.cpp
	${W}/src/backend/phasetable.cpp
	${W}/src/backend/tii-decoder.cpp
	${W}/src/backend/protTables.cpp
	${W}/src/backend/radio-receiver.cpp
	${W}/src/backend/tools.cpp
	${W}/src/backend/uep-protection.cpp
	${W}/src/backend/viterbi.cpp
	${W}/src/various/Xtan2.cpp
	${W}/src/various/channels.cpp
	${W}/src/various/fft.cpp
	${W}/src/various/profiling.cpp
	${W}/src/libs/fec/decode_rs_char.c
	${W}/src/libs/fec/encode_rs_char.c
	${W}/src/libs/fec/init_rs_char.c
	${W}/src/input/raw_file.cpp
)
set(biblioteci Threads::Threads)
set(antete ${W}/src ${W}/src/backend ${W}/src/output ${W}/src/various ${W}/src/input ${W}/src/libs/fec)

if(HDS_KISSFFT)
	add_definitions(-DKISSFFT)
	list(APPEND surse ${W}/src/libs/kiss_fft/kiss_fft.c)
	list(APPEND antete ${W}/src/libs/kiss_fft)
else()
	find_package(FFTW3f REQUIRED)
	list(APPEND antete ${FFTW3F_INCLUDE_DIRS})
	list(APPEND biblioteci ${FFTW3F_LIBRARIES})
endif()

if(HDS_RTLSDR)
	find_package(LibRTLSDR REQUIRED)
	add_definitions(-DHAVE_RTLSDR)
	list(APPEND surse ${W}/src/input/rtl_sdr.cpp)
	list(APPEND antete ${LIBRTLSDR_INCLUDE_DIRS})
	list(APPEND biblioteci ${LIBRTLSDR_LIBRARIES})
endif()

add_executable(hds-dab-sdr ${surse})
target_include_directories(hds-dab-sdr PRIVATE ${antete})
target_link_libraries(hds-dab-sdr ${biblioteci})
install(TARGETS hds-dab-sdr RUNTIME DESTINATION bin)
