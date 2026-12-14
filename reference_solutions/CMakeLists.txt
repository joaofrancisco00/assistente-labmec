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

# ── Integrações com APIs externas (tasks 16–19) ───────────────────────────────
# Cada receita só entra se a biblioteca parceira for encontrada: o build das
# receitas antigas não passa a exigir Gmsh/Eigen/nlohmann. Funciona em Linux,
# macOS e Windows (MSYS2: -DCMAKE_PREFIX_PATH=/ucrt64 se preciso).
get_target_property(_pz_deps NeoPZ::pz INTERFACE_LINK_LIBRARIES)
if(_pz_deps MATCHES "OpenMP::")
    find_package(OpenMP REQUIRED)   # libpz estático (MSYS2) exporta OpenMP::OpenMP_CXX
endif()

add_executable(metis_lapack_eigen task_18_metis_lapack_eigen/metis_lapack_eigen.cpp)
target_link_libraries(metis_lapack_eigen PRIVATE NeoPZ::pz)
target_include_directories(metis_lapack_eigen PRIVATE ${PZ_INCLUDE_DIRS})

find_path(GMSH_INCLUDE_DIR gmsh.h)
find_library(GMSH_LIBRARY NAMES gmsh libgmsh)
if(GMSH_INCLUDE_DIR AND GMSH_LIBRARY)
    add_executable(gmsh_api task_16_gmsh_api/gmsh_api.cpp)
    target_link_libraries(gmsh_api PRIVATE NeoPZ::pz ${GMSH_LIBRARY})
    target_include_directories(gmsh_api PRIVATE ${PZ_INCLUDE_DIRS} ${GMSH_INCLUDE_DIR})
else()
    message(STATUS "Gmsh SDK nao encontrado: receita gmsh_api pulada")
endif()

find_package(nlohmann_json 3 QUIET)
if(nlohmann_json_FOUND)
    add_executable(json_problem_data task_17_json_problem_data/json_problem_data.cpp)
    target_link_libraries(json_problem_data PRIVATE NeoPZ::pz nlohmann_json::nlohmann_json)
    target_include_directories(json_problem_data PRIVATE ${PZ_INCLUDE_DIRS})
    # o binário lê ./problem.json
    configure_file(task_17_json_problem_data/problem.json problem.json COPYONLY)
else()
    message(STATUS "nlohmann_json nao encontrado: receita json_problem_data pulada")
endif()

find_package(Eigen3 QUIET NO_MODULE)
if(TARGET Eigen3::Eigen)
    add_executable(eigen_interop task_19_eigen_interop/eigen_interop.cpp)
    target_link_libraries(eigen_interop PRIVATE NeoPZ::pz Eigen3::Eigen)
    target_include_directories(eigen_interop PRIVATE ${PZ_INCLUDE_DIRS})
else()
    message(STATUS "Eigen3 nao encontrado: receita eigen_interop pulada")
endif()

# ── Padrões dos projetos LabMeC (tasks 20–23) ────────────────────────────────
foreach(alvo_fonte
        "multiphysics_material;task_20_multiphysics_material/multiphysics_material.cpp"
        "time_newton_loop;task_21_time_newton_loop/time_newton_loop.cpp"
        "convergence_analytic;task_22_convergence_analytic/convergence_analytic.cpp"
        "refinement_refpattern;task_23_refinement_refpattern/refinement_refpattern.cpp")
    list(GET alvo_fonte 0 alvo)
    list(GET alvo_fonte 1 fonte)
    add_executable(${alvo} ${fonte})
    target_link_libraries(${alvo} PRIVATE NeoPZ::pz)
    target_include_directories(${alvo} PRIVATE ${PZ_INCLUDE_DIRS})
endforeach()

# ── Solver esparso direto: Pardiso (MKL) / MUMPS com fallback (task 24) ──────
add_executable(pardiso_sparse task_24_pardiso_sparse/pardiso_sparse.cpp)
target_link_libraries(pardiso_sparse PRIVATE NeoPZ::pz)
target_include_directories(pardiso_sparse PRIVATE ${PZ_INCLUDE_DIRS})

# ── Uso real no LabMeC: hibrido com Lagrange/condensacao e solver iterativo (tasks 25–26) ──
foreach(alvo_fonte
        "hybrid_mixed_lagrange;task_25_hybrid_mixed_lagrange/hybrid_mixed_lagrange.cpp"
        "iterative_solver;task_26_iterative_solver/iterative_solver.cpp")
    list(GET alvo_fonte 0 alvo)
    list(GET alvo_fonte 1 fonte)
    add_executable(${alvo} ${fonte})
    target_link_libraries(${alvo} PRIVATE NeoPZ::pz)
    target_include_directories(${alvo} PRIVATE ${PZ_INCLUDE_DIRS})
endforeach()

# ── Elasticidade com contorno por lado: viga engastada e placa (task 27) ──
add_executable(cantilever_plate task_27_cantilever_plate/cantilever_plate.cpp)
target_link_libraries(cantilever_plate PRIVATE NeoPZ::pz)
target_include_directories(cantilever_plate PRIVATE ${PZ_INCLUDE_DIRS})
