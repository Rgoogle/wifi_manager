cmake_minimum_required(VERSION 3.0.2)
project(wifi_manager)

## Compile as C++11, supported in ROS Kinetic and newer
# add_compile_options(-std=c++11)

## Find catkin macros and libraries
find_package(catkin REQUIRED COMPONENTS
  actionlib
  actionlib_msgs
  message_generation
  rospy
  std_msgs
)

catkin_python_setup()

## Generate messages in the 'msg' folder
add_message_files(
  FILES
  WifiNetwork.msg
)

## Generate actions in the 'action' folder
add_action_files(
  FILES
  ScanWifi.action
  ConnectWifi.action
  SetWifiState.action
  SetHotspotState.action
)

## Generate added messages and services with any dependencies listed here
generate_messages(
  DEPENDENCIES
  actionlib_msgs
  std_msgs
)

catkin_package(
#  INCLUDE_DIRS include
#  LIBRARIES wifi_manager
 CATKIN_DEPENDS actionlib actionlib_msgs message_runtime rospy std_msgs
#  DEPENDS system_lib
)

include_directories(
  ${catkin_INCLUDE_DIRS}
)

## Mark executable scripts (Python etc.) for installation
catkin_install_python(PROGRAMS
  src/wifi_node.py
  src/test_nodes/test_node_manual.py
  src/test_nodes/test_node_serial.py
  DESTINATION ${CATKIN_PACKAGE_BIN_DESTINATION}
)

## Install Action definitions
install(DIRECTORY action/
  DESTINATION ${CATKIN_PACKAGE_SHARE_DESTINATION}/action
)

