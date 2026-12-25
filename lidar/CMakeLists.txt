cmake_minimum_required(VERSION 3.16)
project(zebline_lidar LANGUAGES C CXX)  # PCL's VTK dependency needs C too
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(PCL REQUIRED COMPONENTS common io filters search segmentation)

add_executable(rack_sim rack_sim.cpp)

add_executable(slot_detect slot_detect.cpp)
target_include_directories(slot_detect SYSTEM PRIVATE ${PCL_INCLUDE_DIRS})
target_link_libraries(slot_detect PRIVATE ${PCL_LIBRARIES})
