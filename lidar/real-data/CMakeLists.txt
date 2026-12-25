cmake_minimum_required(VERSION 3.16)
project(zebline_real_lidar LANGUAGES C CXX)
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(PCL REQUIRED COMPONENTS common search segmentation)

add_executable(real_detect real_detect.cpp)
target_include_directories(real_detect SYSTEM PRIVATE ${PCL_INCLUDE_DIRS})
target_link_libraries(real_detect PRIVATE ${PCL_LIBRARIES})
