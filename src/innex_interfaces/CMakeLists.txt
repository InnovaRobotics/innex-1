cmake_minimum_required(VERSION 3.8)
project(innex_interfaces)

find_package(ament_cmake REQUIRED)
find_package(action_msgs REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(std_msgs REQUIRED)

rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/MechanismCommand.msg"
  "msg/MechanismState.msg"
  "action/Excavate.action"
  "action/Dump.action"
  DEPENDENCIES std_msgs action_msgs
)

ament_export_dependencies(rosidl_default_runtime)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  find_package(ament_cmake_xmllint REQUIRED)
  ament_xmllint()
  ament_add_pytest_test(test_interfaces test/test_interfaces.py)
endif()

ament_package()
