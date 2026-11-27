# Compila as soluções de referência contra o NeoPZ real instalado.
#
# Este é o teste de verdade das receitas: se algo aqui parar de compilar,
# a receita correspondente (e a página da wiki gerada a partir dela) está
# ensinando código quebrado ao assistente — corrigir antes de reindexar.
#
# Uso:
#   cmake -S reference_solutions -B reference_solutions/build \
#         -DNeoPZ_DIR=/opt/neopz/lib/cmake/neopz
#   cmake --build reference_solutions/build -j4

cmake_minimum_required(VERSION 3.14)
project(ReceitasLabMeC CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(NeoPZ REQUIRED)

add_executable(poisson2d       task_03_poisson2d/poisson.cpp)
add_executable(elasticidade2d  task_04_elasticidade2d/elasticidade.cpp)
add_executable(darcy_misto2d   task_05_darcy_misto/darcy_misto.cpp)
add_executable(darcy_h1_2d     task_06_darcy_h1/darcy_h1.cpp)
add_executable(manual_geomesh  task_07_manual_geomesh/manual_geomesh.cpp)
add_executable(l2projection    task_08_l2projection/l2projection.cpp)
add_executable(elasticidade3d  task_09_elasticidade3d/elasticidade3d.cpp)
add_executable(darcy_misto_hdivcreator task_10_darcy_misto_hdivcreator/darcy_misto_hdivcreator.cpp)
add_executable(gmsh_reader     task_11_gmsh_reader/gmsh_reader.cpp)
add_executable(gengrid2d       task_12_gengrid2d/gengrid2d.cpp)
add_executable(custom_material task_13_custom_material/custom_material.cpp)
add_executable(h1_approx_creator task_14_h1_approx_creator/h1_approx_creator.cpp)
add_executable(hcurl_projection task_15_hcurl_projection/hcurl_projection.cpp)

foreach(alvo poisson2d elasticidade2d darcy_misto2d darcy_h1_2d manual_geomesh l2projection elasticidade3d darcy_misto_hdivcreator gmsh_reader gengrid2d custom_material h1_approx_creator hcurl_projection)
    target_link_libraries(${alvo} PRIVATE NeoPZ::pz)
    target_include_directories(${alvo} PRIVATE ${PZ_INCLUDE_DIRS})
endforeach()
