# LabDesk Windows 上位机，使用 Qt 6 Widgets 和 MinGW 构建。
cmake_minimum_required(VERSION 3.21)
project(LabDesk LANGUAGES CXX)

# 使用 C++17；本机 Qt 6.8.3 安装在 D:/Qt 下，可按实际环境修改。
set(CMAKE_CXX_STANDARD 17)
# 换机器时改成你的 Qt 安装路径，或用 -DCMAKE_PREFIX_PATH=... 覆盖。
list(APPEND CMAKE_PREFIX_PATH "D:/Qt/6.8.3/mingw_64")
find_package(Qt6 REQUIRED COMPONENTS Widgets SerialPort Network)
set(CMAKE_AUTOMOC ON)
enable_language(RC)

# 程序入口和界面/采集头文件都作为目标源码，便于 Qt Creator 索引。
add_executable(LabDesk WIN32 main.cpp media.cpp monitor.h controls.h settings.h appearance.h theme_editor.h daily_link.h planner.h glass.h timewheel.h)
target_sources(LabDesk PRIVATE labdesk.rc)
set_property(SOURCE labdesk.rc PROPERTY OBJECT_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/labdesk.ico")
qt_add_resources(LabDesk brand PREFIX "/" FILES labdesk.ico)

# PROJECT_CONFIG 供程序优先读取源码目录旁的 config/。
option(LABDESK_PORTABLE "Use only configuration next to the distribution" OFF)
target_compile_definitions(LabDesk PRIVATE NOMINMAX WIN32_LEAN_AND_MEAN)
if(LABDESK_PORTABLE)
    target_compile_definitions(LabDesk PRIVATE LABDESK_BOARD_HOST="labdesk.local")
else()
    target_compile_definitions(LabDesk PRIVATE PROJECT_CONFIG="${CMAKE_CURRENT_SOURCE_DIR}/../config" LABDESK_BOARD_HOST="192.168.1.100")
endif()
# WinRT、IP Helper 和系统托盘相关依赖。
target_link_libraries(LabDesk PRIVATE Qt6::Widgets Qt6::SerialPort Qt6::Network runtimeobject iphlpapi ole32 uuid shell32 bcrypt)

# 构建后自动复制 Qt 运行库到输出目录，方便直接运行 LabDesk.exe。
add_custom_command(TARGET LabDesk POST_BUILD COMMAND "$<TARGET_FILE_DIR:Qt6::qmake>/windeployqt.exe" --no-translations --no-opengl-sw --no-system-d3d-compiler "$<TARGET_FILE:LabDesk>")
