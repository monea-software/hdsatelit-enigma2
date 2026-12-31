# hds-traducator (Monea Software pentru HD Satelit, MIT): proiectul de constructie. Leaga static sentencepiece 0.2.0
# (Apache-2.0) si CTranslate2 4.9.2 (MIT, cu ruy Apache-2.0, cpuinfo BSD-2-Clause, spdlog MIT), construite ca
# subproiecte, numai pentru procesor; iese un singur program, fara biblioteci de impachetat.
# HDS_SPM_DIR si HDS_CT2_DIR = dosarele surselor (reteta le da pe linia lui cmake).
cmake_minimum_required(VERSION 3.16)
project(hds_traducator C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# sentencepiece: numai biblioteca statica (protobuf-lite si .pb.cc din sursele lui, fara protoc)
set(SPM_ENABLE_SHARED OFF CACHE BOOL "" FORCE)
set(SPM_ENABLE_TCMALLOC OFF CACHE BOOL "" FORCE)
set(SPM_BUILD_TEST OFF CACHE BOOL "" FORCE)
add_subdirectory(${HDS_SPM_DIR} spm EXCLUDE_FROM_ALL)
# gcc 16: antetul lui sentencepiece foloseste uint32_t fara <cstdint>
target_compile_options(sentencepiece-static PRIVATE -include cstdint)

# CTranslate2: static, ruy pentru inmultirile de matrice, fara MKL/oneDNN/OpenBLAS/CUDA/OpenMP, fara CLI si probe
set(BUILD_SHARED_LIBS OFF CACHE BOOL "" FORCE)
set(WITH_MKL OFF CACHE BOOL "" FORCE)
set(WITH_DNNL OFF CACHE BOOL "" FORCE)
set(WITH_OPENBLAS OFF CACHE BOOL "" FORCE)
set(WITH_ACCELERATE OFF CACHE BOOL "" FORCE)
set(WITH_CUDA OFF CACHE BOOL "" FORCE)
set(WITH_RUY ON CACHE BOOL "" FORCE)
set(OPENMP_RUNTIME NONE CACHE STRING "" FORCE)
set(BUILD_CLI OFF CACHE BOOL "" FORCE)
set(BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(ENABLE_CPU_DISPATCH OFF CACHE BOOL "" FORCE)
add_subdirectory(${HDS_CT2_DIR} ct2 EXCLUDE_FROM_ALL)

add_executable(hds-traducator hds-traducator.cpp)
target_include_directories(hds-traducator PRIVATE ${HDS_SPM_DIR}/src ${HDS_CT2_DIR}/include)
target_compile_options(hds-traducator PRIVATE -Wall -Wextra -Wno-psabi)
target_link_libraries(hds-traducator PRIVATE ctranslate2 sentencepiece-static pthread dl)
install(TARGETS hds-traducator RUNTIME DESTINATION bin)
